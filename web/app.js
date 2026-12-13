// The Integral Calculator page: inputs, the engine workers, results and graph.
"use strict";

(() => {
  const STATUS = {
    python: "Loading Python…",
    calculator: "Loading calculator…",
    ready: "Ready",
    calculating: "Calculating…",
    numerical: "Loading numerical tools…",
    graph: "Drawing graph…",
    cancelled: "Cancelled",
  };
  const AUTO = "Auto";
  const THEME = "Classic";
  // The exact or improper attempt's calculation time, in ms. Tests lower it
  // with ?exactLimit=N (seconds), honoured on a local test server only.
  const EXACT_LIMIT_MS = (() => {
    if (!["localhost", "127.0.0.1"].includes(location.hostname)) return 20000;
    const seconds = Number(new URLSearchParams(location.search).get("exactLimit"));
    return seconds > 0 ? seconds * 1000 : 20000;
  })();
  const TIMED_OUT = Symbol("timed out");
  // Phones and small-memory devices keep one Pyodide worker, not a warm spare:
  // two full instances can get the tab killed (iOS Safari in particular).
  const LEAN =
    window.matchMedia("(pointer: coarse)").matches || (navigator.deviceMemory || 8) <= 4;
  const FIELD_IDS = ["upper", "lower", "function", "parameters"];
  // The inputs kept across the reload that brings in a new version.
  const UPDATE_KEY = "ic-update-inputs";

  class StoppedError extends Error {
    constructor() {
      super("The worker was stopped.");
      this.name = "StoppedError";
    }
  }

  // One Pyodide worker and the calls waiting for its replies.
  class EngineWorker {
    constructor(onProgress) {
      this.onProgress = onProgress;
      this.isReady = false;
      this.stopped = false;
      this.lastProgress = "";
      this.info = null;
      this.nextId = 1;
      this.pending = new Map();
      this.ready = new Promise((resolve, reject) => {
        this.resolveReady = resolve;
        this.rejectReady = reject;
      });
      this.ready.catch(() => {});
      this.worker = new Worker("worker.js", {type: "module"});
      this.worker.onmessage = (event) => this.receive(event.data || {});
      this.worker.onerror = (event) => {
        event.preventDefault();
        this.fail(new Error(event.message || "The calculator stopped unexpectedly."));
      };
      this.worker.postMessage({type: "init"});
    }

    receive(message) {
      if (this.stopped) return;
      if (message.type === "progress") {
        this.lastProgress = message.text;
        this.onProgress(this, message.text);
      } else if (message.type === "ready") {
        this.isReady = true;
        this.info = message.info;
        this.resolveReady(message.info);
      } else if (message.type === "reply" || message.type === "failed") {
        if (message.id === "init") {
          this.fail(new Error(message.message));
          return;
        }
        const call = this.pending.get(message.id);
        if (!call) return;
        this.pending.delete(message.id);
        if (message.type === "reply") call.resolve(message.value);
        else call.reject(new Error(message.message));
      }
    }

    call(type, fields = {}) {
      if (this.stopped) return Promise.reject(new StoppedError());
      const id = this.nextId++;
      return new Promise((resolve, reject) => {
        this.pending.set(id, {resolve, reject});
        this.worker.postMessage({...fields, type, id});
      });
    }

    fail(error) {
      this.rejectReady(error);
      for (const call of this.pending.values()) call.reject(error);
      this.pending.clear();
    }

    terminate() {
      if (this.stopped) return;
      this.stopped = true;
      this.worker.terminate();
      this.fail(new StoppedError());
    }
  }

  // The active worker and, except on lean devices, a warm spare. Cancel and the
  // time limit stop the active worker and promote the spare, so the next call
  // starts at once; without a spare a fresh worker starts cold.
  class WorkerPool {
    constructor(onProgress) {
      this.onProgress = onProgress;
      this.spare = null;
      this.active = this.spawn();
      this.warm(this.active);
    }

    spawn() {
      const worker = new EngineWorker((source, text) => {
        if (source === this.active) this.onProgress(text);
      });
      worker.ready.catch(() => {
        // A spare that failed to start is dropped, never promoted.
        if (worker === this.spare) {
          this.spare = null;
          worker.terminate();
        }
      });
      return worker;
    }

    // Preload scipy and matplotlib on the active worker, then start a spare
    // (by then the files are in the browser's cache) and preload it too.
    warm(worker) {
      worker.ready
        .then(() => worker.call("preload").catch(() => {}))
        .then(() => {
          if (LEAN || worker !== this.active || this.spare) return;
          const spare = this.spawn();
          this.spare = spare;
          return spare.ready.then(() => spare.call("preload"));
        })
        .catch(() => {});
    }

    promote() {
      this.active.terminate();
      this.active = this.spare || this.spawn();
      this.spare = null;
      this.warm(this.active);
    }

    // The active worker once it is ready, following any promotion meanwhile.
    // An active worker that failed to start is replaced once before giving up.
    async whenReady() {
      let replaced = false;
      for (;;) {
        const worker = this.active;
        try {
          await worker.ready;
          if (worker === this.active) return worker;
        } catch (error) {
          if (worker !== this.active) continue;
          if (replaced || error instanceof StoppedError) throw error;
          replaced = true;
          this.promote();
        }
      }
    }
  }

  // Calculation time: it stops while the worker loads packages or restarts.
  class Clock {
    constructor() {
      this.total = 0;
      this.since = null;
      this.done = false;
      this.listeners = [];
    }

    get running() {
      return this.since !== null;
    }

    resume() {
      if (this.done || this.running) return;
      this.since = performance.now();
      this.listeners.forEach((listener) => listener(true));
    }

    pause() {
      if (!this.running) return;
      this.total += performance.now() - this.since;
      this.since = null;
      this.listeners.forEach((listener) => listener(false));
    }

    stop() {
      this.pause();
      this.done = true;
      return this.total / 1000;
    }
  }

  // Calls back after `limit` ms of the clock running.
  function clockTimer(clock, limit, callback) {
    let left = limit;
    let timer = null;
    let startedAt = 0;
    const run = (running) => {
      if (running && timer === null) {
        startedAt = performance.now();
        timer = setTimeout(callback, left);
      } else if (!running && timer !== null) {
        clearTimeout(timer);
        timer = null;
        left = Math.max(0, left - (performance.now() - startedAt));
      }
    };
    clock.listeners.push(run);
    run(clock.running);
    return () => {
      clock.listeners.splice(clock.listeners.indexOf(run), 1);
      if (timer !== null) clearTimeout(timer);
    };
  }

  const $ = (id) => document.getElementById(id);
  const fields = Object.fromEntries(FIELD_IDS.map((id) => [id, $(id)]));
  const ui = {
    calculate: $("calculate"),
    cancel: $("cancel"),
    reset: $("reset"),
    examples: $("examples"),
    method: $("method"),
    moreOptions: $("more-options"),
    options: $("options"),
    error: $("error"),
    graph: $("graph"),
    status: $("status"),
    detail: $("status-detail"),
    version: $("version"),
    summary: $("summary"),
    steps: $("steps"),
  };

  const state = {
    busy: false,
    token: 0,
    clock: null,
    info: null,
    exampleRows: [],
    // A method restored after an update, set once the method list exists.
    restoredMethod: null,
    // Called whenever a calculation ends (see the service worker below).
    onIdle: () => {},
  };

  function setStatus(text) {
    ui.status.textContent = text;
  }

  function setBusy(busy) {
    state.busy = busy;
    document.body.dataset.busy = String(busy);
    ui.calculate.disabled = busy;
    ui.cancel.hidden = !busy;
    if (!busy) state.onIdle();
  }

  function onProgress(text) {
    // Before the first ready the loading steps show; later only during a calculation.
    if (state.busy || !state.info) setStatus(text);
    const clock = state.clock;
    if (!clock) return;
    if (text === STATUS.numerical) clock.pause();
    else if (text === STATUS.calculating) clock.resume();
  }

  function onFailed(error) {
    showError(`The calculator could not load: ${error.message}`);
  }

  // ---- result pages -------------------------------------------------------

  function frameReady(frame) {
    if (!frame.readyPromise) {
      frame.readyPromise = new Promise((resolve) => {
        const check = () => {
          const win = frame.contentWindow;
          if (win && win.resultWorkspace && frame.contentDocument.readyState === "complete") {
            watchFrameHeight(frame);
            resolve(win.resultWorkspace);
            return true;
          }
          return false;
        };
        if (!check()) frame.addEventListener("load", check);
      });
    }
    return frame.readyPromise;
  }

  function fitFrame(frame) {
    const workspace = frame.contentWindow && frame.contentWindow.resultWorkspace;
    if (!workspace) return;
    const height = workspace.contentHeight();
    if (height > 0) frame.style.height = `${height}px`;
  }

  function watchFrameHeight(frame) {
    const win = frame.contentWindow;
    const observer = new win.ResizeObserver(() => fitFrame(frame));
    for (const child of win.document.body.children) {
      if (child.tagName !== "SCRIPT") observer.observe(child);
    }
  }

  async function showPayload(data) {
    const parts = [
      [ui.summary, "summary"],
      [ui.steps, "steps"],
    ];
    await Promise.all(
      parts.map(async ([frame, part]) => {
        const workspace = await frameReady(frame);
        // No height check here: the maths renders a moment later, and the
        // page's ResizeObserver reports the final size.
        workspace.setData({...data, part});
      })
    );
  }

  function showEmpty() {
    if (!state.info) return Promise.resolve();
    return showPayload({model: state.info.empty, labels: state.info.labels, theme: THEME});
  }

  function showError(text) {
    ui.error.textContent = text;
    ui.error.hidden = false;
    hideGraph();
    ui.detail.textContent = "";
    showEmpty();
  }

  function clearError() {
    ui.error.hidden = true;
    ui.error.textContent = "";
  }

  function hideGraph() {
    ui.graph.hidden = true;
    ui.graph.removeAttribute("src");
  }

  function showGraph(svg) {
    if (!svg) {
      hideGraph();
      return;
    }
    ui.graph.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
    ui.graph.hidden = false;
  }

  function showResult(payload, seconds) {
    const model = {...payload.model, elapsed: seconds};
    // The desktop fills the steps in after the summary; here they come together.
    if (model.steps_state === "loading") {
      model.steps = payload.steps || [];
      model.steps_state = model.steps.length ? "available" : "unavailable";
    }
    return showPayload({model, labels: payload.labels, theme: payload.theme || THEME});
  }

  // ---- calculating --------------------------------------------------------

  function readRequest() {
    const value = (id) => fields[id].getValue("ascii-math") || "";
    return {
      function: value("function"),
      parameters: value("parameters"),
      lower: value("lower"),
      upper: value("upper"),
      method: ui.method.value || AUTO,
      // Named in the timeout message, as the desktop names its own limit.
      limit_seconds: EXACT_LIMIT_MS / 1000,
    };
  }

  function exactWithLimit(worker, started, clock) {
    return new Promise((resolve, reject) => {
      const stopTimer = clockTimer(clock, EXACT_LIMIT_MS, () => resolve(TIMED_OUT));
      worker.call("exact", {context: started.context, path: started.path}).then(
        (value) => {
          stopTimer();
          resolve(value);
        },
        (error) => {
          stopTimer();
          reject(error);
        }
      );
    });
  }

  // Waits for a ready worker with the clock stopped, so start-up never counts.
  function readyWorker(clock) {
    clock.pause();
    return pool.whenReady();
  }

  async function run(token, request) {
    const live = () => token === state.token;
    const clock = new Clock();
    state.clock = clock;
    let worker = await readyWorker(clock);
    if (!live()) return;
    // The first worker may have failed and been replaced before this one.
    if (!state.info) onReady(worker.info);
    setStatus(STATUS.calculating);
    clock.resume();

    const started = await worker.call("start", {request});
    if (!live()) return;
    if (started.error) {
      finish(token, () => showError(started.error));
      return;
    }

    let result;
    if (started.needs_exact) {
      result = await exactWithLimit(worker, started, clock);
      if (!live()) return;
      if (result === TIMED_OUT && started.timeout_error) {
        // An indefinite integral has no numerical value: the desktop shows its
        // timeout error, so the page does too.
        clock.stop();
        pool.promote();
        finish(token, () => showError(started.timeout_error));
        return;
      }
      if (result === TIMED_OUT) {
        clock.pause();
        pool.promote();
        worker = await readyWorker(clock);
        if (!live()) return;
        setStatus(STATUS.calculating);
        clock.resume();
        result = await worker.call("fallback", {context: started.context, path: started.path});
      }
    } else {
      result = await worker.call("numerical", {context: started.context, method: request.method});
    }
    if (!live()) return;
    const seconds = clock.stop();
    state.clock = null;

    if (result.cancelled) {
      setBusy(false);
      setStatus(STATUS.cancelled);
      return;
    }
    if (result.error) {
      finish(token, () => showError(result.error));
      return;
    }

    // The previous graph belongs to the previous result.
    hideGraph();
    await showResult(result, seconds);
    ui.detail.textContent = `${request.method}  ${seconds.toFixed(3)} s`;
    if (!live()) return;
    if (result.plot) {
      setStatus(STATUS.graph);
      try {
        showGraph(await worker.call("graph", {plot: result.plot}));
      } catch (error) {
        if (!live()) return;
        console.error("graph:", error);
      }
    }
    finish(token);
  }

  function finish(token, then) {
    if (token !== state.token) return;
    state.clock = null;
    if (then) then();
    setBusy(false);
    setStatus(STATUS.ready);
  }

  function calculate() {
    if (state.busy) return;
    const request = readRequest();
    const token = ++state.token;
    setBusy(true);
    clearError();
    // Before the engine is ready the press is queued: run() waits for it,
    // and the status shows the loading step the worker is on.
    const active = pool.active;
    setStatus(active.isReady ? STATUS.calculating : active.lastProgress || STATUS.python);
    run(token, request).catch((error) => {
      if (token !== state.token || error instanceof StoppedError) return;
      // web_api catches Python errors, so a thrown failure means the worker
      // itself is in trouble (say out of memory): replace it.
      pool.promote();
      finish(token, () => showError(error.message));
    });
  }

  function cancel() {
    if (!state.busy) return;
    state.token++;
    state.clock = null;
    pool.promote();
    setBusy(false);
    setStatus(STATUS.cancelled);
  }

  function reset() {
    if (state.busy) cancel();
    for (const field of Object.values(fields)) {
      field.setValue("", {silenceNotifications: true});
    }
    updateFunctionWidth();
    ui.method.value = AUTO;
    clearError();
    hideGraph();
    ui.detail.textContent = "";
    showEmpty();
    if (pool.active.isReady) setStatus(STATUS.ready);
  }

  // ---- inputs -------------------------------------------------------------

  // The function field grows with its content, as on the desktop.
  function updateFunctionWidth() {
    const field = fields.function;
    const container = field.closest(".field");
    const ascii = field.getValue("ascii-math") || "";
    const latex = field.getValue("latex") || "";
    const complexity = Math.max(ascii.length, Math.ceil(latex.length * 0.72));
    const row = container.parentElement.clientWidth || window.innerWidth;
    const available = Math.max(190, row - 256);
    const width = Math.max(190, Math.min(560, available, 112 + complexity * 11));
    container.style.setProperty("--function-width", `${width}px`);
  }

  function setupFields() {
    for (const field of Object.values(fields)) {
      field.mathVirtualKeyboardPolicy = "auto";
      field.setAttribute("aria-label", field.closest(".field").querySelector("label").textContent);
      // MathLive turns "in" into the "element of" sign, so "inf" became "∈ f".
      // Here "inf" means infinity, as in the desktop editor.
      field.inlineShortcuts = {...field.inlineShortcuts, inf: "\\infty"};
      field.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          calculate();
        }
      });
    }
    fields.function.addEventListener("input", updateFunctionWidth);
    window.addEventListener("resize", updateFunctionWidth);
    updateFunctionWidth();
  }

  function setOptionsOpen(open) {
    ui.options.hidden = !open;
    ui.moreOptions.setAttribute("aria-expanded", String(open));
  }

  function fillSelect(select, items) {
    select.replaceChildren(
      ...items.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      })
    );
  }

  function applyExample(row) {
    for (const id of FIELD_IDS) {
      fields[id].setValue(row[id] || "", {format: "ascii-math", silenceNotifications: true});
    }
    updateFunctionWidth();
    const method = row.method || AUTO;
    ui.method.value = method;
    if (method !== AUTO) setOptionsOpen(true);
  }

  function onReady(info) {
    state.info = info;
    fillSelect(
      ui.method,
      info.methods.map((name) => [name, name])
    );
    const method = state.restoredMethod;
    state.restoredMethod = null;
    if (method && info.methods.includes(method)) {
      ui.method.value = method;
      if (method !== AUTO) setOptionsOpen(true);
    }
    ui.method.disabled = false;
    state.exampleRows = info.examples;
    fillSelect(ui.examples, [
      ["", "Examples…"],
      ...info.examples.map((row, index) => [String(index), row.label]),
    ]);
    ui.examples.disabled = false;
    if (!state.busy) {
      setStatus(STATUS.ready);
      showEmpty();
    }
  }

  // ---- updates ------------------------------------------------------------

  // Keeps the four fields (as MathLive values) and the method for the reload.
  function saveInputs() {
    const method = state.info ? ui.method.value : state.restoredMethod;
    const saved = {method: method || AUTO, fields: {}};
    for (const id of FIELD_IDS) saved.fields[id] = fields[id].getValue();
    try {
      sessionStorage.setItem(UPDATE_KEY, JSON.stringify(saved));
    } catch (error) {
      // Storage may be unavailable (a private window, say); the reload still happens.
    }
  }

  // Puts back what saveInputs kept, once, without calculating.
  function restoreInputs() {
    let saved = null;
    try {
      saved = JSON.parse(sessionStorage.getItem(UPDATE_KEY) || "null");
      sessionStorage.removeItem(UPDATE_KEY);
    } catch (error) {
      return;
    }
    if (!saved || typeof saved.fields !== "object") return;
    for (const id of FIELD_IDS) {
      fields[id].setValue(String(saved.fields[id] || ""), {silenceNotifications: true});
    }
    updateFunctionWidth();
    state.restoredMethod = saved.method || AUTO;
  }

  ui.calculate.addEventListener("click", calculate);
  ui.cancel.addEventListener("click", cancel);
  ui.reset.addEventListener("click", reset);
  ui.moreOptions.addEventListener("click", () => setOptionsOpen(ui.options.hidden));
  ui.examples.addEventListener("change", () => {
    const row = state.exampleRows[Number(ui.examples.value)];
    if (ui.examples.value !== "" && row) applyExample(row);
    ui.examples.value = "";
  });

  setupFields();
  restoreInputs();
  setBusy(false);
  setStatus(STATUS.python);

  const pool = new WorkerPool(onProgress);
  // Follows a promotion, in case Calculate was cancelled while the first worker loaded.
  pool.whenReady().then((worker) => onReady(worker.info), onFailed);

  // Offline support. It is optional: without it the page works online as before.
  if ("serviceWorker" in navigator) {
    // A new service worker takes over at once and brings the new files, so a page
    // loaded from the old ones reloads, once. Not on the first visit, where the
    // service worker only takes over a page that is already complete. Never in
    // the middle of a calculation: the reload waits for it to end, and the
    // inputs come back afterwards (without calculating).
    const hadController = Boolean(navigator.serviceWorker.controller);
    let updated = false;
    let reloaded = false;
    state.onIdle = () => {
      if (!updated || reloaded || state.busy) return;
      reloaded = true;
      saveInputs();
      location.reload();
    };
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!hadController) return;
      updated = true;
      state.onIdle();
    });
    navigator.serviceWorker.register("sw.js", {updateViaCache: "none"}).catch(() => {});
  }

  fetch("version.json")
    .then((response) => (response.ok ? response.json() : null))
    .then((data) => {
      if (data && data.version) ui.version.textContent = `Integral Calculator v${data.version}`;
    })
    .catch(() => {});
})();
