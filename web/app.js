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
    constructor(OnProgress) {
      this.OnProgress = OnProgress;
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
        this.OnProgress(this, message.text);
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
    constructor(OnProgress) {
      this.OnProgress = OnProgress;
      this.spare = null;
      this.active = this.spawn();
      this.warm(this.active);
    }

    spawn() {
      const worker = new EngineWorker((source, text) => {
        if (source === this.active) this.OnProgress(text);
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
  function ClockTimer(clock, limit, callback) {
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
  const g_mapFields = Object.fromEntries(FIELD_IDS.map((id) => [id, $(id)]));
  const g_ctl = {
    cmdCalculate: $("calculate"),
    cmdCancel: $("cancel"),
    cmdReset: $("reset"),
    cboExamples: $("examples"),
    cboMethod: $("method"),
    cmdOptions: $("more-options"),
    pnlOptions: $("options"),
    lblError: $("error"),
    imgGraph: $("graph"),
    lblStatus: $("status"),
    lblDetail: $("status-detail"),
    lblVersion: $("version"),
    frmSummary: $("summary"),
    frmSteps: $("steps"),
  };

  const g_app = {
    bBusy: false,
    nToken: 0,
    tmrCalc: null,
    pInfo: null,
    aExamples: [],
    // A method restored after an update, set once the method list exists.
    szSavedMethod: null,
    // Called whenever a calculation ends (see the service worker below).
    fnOnIdle: () => {},
  };

  function SetStatus(text) {
    g_ctl.lblStatus.textContent = text;
  }

  function SetBusy(busy) {
    g_app.bBusy = busy;
    document.body.dataset.busy = String(busy);
    g_ctl.cmdCalculate.disabled = busy;
    g_ctl.cmdCancel.hidden = !busy;
    if (!busy) g_app.fnOnIdle();
  }

  function OnProgress(text) {
    // Before the first ready the loading steps show; later only during a calculation.
    if (g_app.bBusy || !g_app.pInfo) SetStatus(text);
    const clock = g_app.tmrCalc;
    if (!clock) return;
    if (text === STATUS.numerical) clock.pause();
    else if (text === STATUS.calculating) clock.resume();
  }

  function OnFailed(error) {
    ShowError(`The calculator could not load: ${error.message}`);
  }

  // ---- result pages -------------------------------------------------------

  function FrameReady(frame) {
    if (!frame.readyPromise) {
      frame.readyPromise = new Promise((resolve) => {
        const check = () => {
          const win = frame.contentWindow;
          if (win && win.resultWorkspace && frame.contentDocument.readyState === "complete") {
            WatchFrameHeight(frame);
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

  function FitFrame(frame) {
    const workspace = frame.contentWindow && frame.contentWindow.resultWorkspace;
    if (!workspace) return;
    const height = workspace.contentHeight();
    if (height > 0) frame.style.height = `${height}px`;
  }

  function WatchFrameHeight(frame) {
    const win = frame.contentWindow;
    const observer = new win.ResizeObserver(() => FitFrame(frame));
    for (const child of win.document.body.children) {
      if (child.tagName !== "SCRIPT") observer.observe(child);
    }
  }

  async function RenderOutput(data) {
    const parts = [
      [g_ctl.frmSummary, "summary"],
      [g_ctl.frmSteps, "steps"],
    ];
    await Promise.all(
      parts.map(async ([frame, part]) => {
        const workspace = await FrameReady(frame);
        // No height check here: the maths renders a moment later, and the
        // page's ResizeObserver reports the final size.
        workspace.setData({...data, part});
      })
    );
  }

  function ClearOutput() {
    if (!g_app.pInfo) return Promise.resolve();
    return RenderOutput({model: g_app.pInfo.empty, labels: g_app.pInfo.labels, theme: THEME});
  }

  function ShowError(text) {
    g_ctl.lblError.textContent = text;
    g_ctl.lblError.hidden = false;
    HideGraph();
    g_ctl.lblDetail.textContent = "";
    ClearOutput();
  }

  function ClearError() {
    g_ctl.lblError.hidden = true;
    g_ctl.lblError.textContent = "";
  }

  function HideGraph() {
    g_ctl.imgGraph.hidden = true;
    g_ctl.imgGraph.removeAttribute("src");
  }

  function ShowGraph(svg) {
    if (!svg) {
      HideGraph();
      return;
    }
    g_ctl.imgGraph.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
    g_ctl.imgGraph.hidden = false;
  }

  function ShowResult(payload, seconds) {
    const model = {...payload.model, elapsed: seconds};
    // The desktop fills the steps in after the summary; here they come together.
    if (model.steps_state === "loading") {
      model.steps = payload.steps || [];
      model.steps_state = model.steps.length ? "available" : "unavailable";
    }
    return RenderOutput({model, labels: payload.labels, theme: payload.theme || THEME});
  }

  // ---- calculating --------------------------------------------------------

  function ReadRequest() {
    const value = (id) => g_mapFields[id].getValue("ascii-math") || "";
    return {
      function: value("function"),
      parameters: value("parameters"),
      lower: value("lower"),
      upper: value("upper"),
      method: g_ctl.cboMethod.value || AUTO,
      // Named in the timeout message, as the desktop names its own limit.
      limit_seconds: EXACT_LIMIT_MS / 1000,
    };
  }

  function ExactWithLimit(worker, started, clock) {
    return new Promise((resolve, reject) => {
      const stopTimer = ClockTimer(clock, EXACT_LIMIT_MS, () => resolve(TIMED_OUT));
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
  function ReadyWorker(clock) {
    clock.pause();
    return pool.whenReady();
  }

  async function RunCalculation(token, request) {
    const live = () => token === g_app.nToken;
    const clock = new Clock();
    g_app.tmrCalc = clock;
    let worker = await ReadyWorker(clock);
    if (!live()) return;
    // The first worker may have failed and been replaced before this one.
    if (!g_app.pInfo) OnReady(worker.info);
    SetStatus(STATUS.calculating);
    clock.resume();

    const started = await worker.call("start", {request});
    if (!live()) return;
    if (started.error) {
      FinishCalculation(token, () => ShowError(started.error));
      return;
    }

    let result;
    if (started.needs_exact) {
      result = await ExactWithLimit(worker, started, clock);
      if (!live()) return;
      if (result === TIMED_OUT && started.timeout_error) {
        // An indefinite integral has no numerical value: the desktop shows its
        // timeout error, so the page does too.
        clock.stop();
        pool.promote();
        FinishCalculation(token, () => ShowError(started.timeout_error));
        return;
      }
      if (result === TIMED_OUT) {
        clock.pause();
        pool.promote();
        worker = await ReadyWorker(clock);
        if (!live()) return;
        SetStatus(STATUS.calculating);
        clock.resume();
        result = await worker.call("fallback", {context: started.context, path: started.path});
      }
    } else {
      result = await worker.call("numerical", {context: started.context, method: request.method});
    }
    if (!live()) return;
    const seconds = clock.stop();
    g_app.tmrCalc = null;

    if (result.cancelled) {
      SetBusy(false);
      SetStatus(STATUS.cancelled);
      return;
    }
    if (result.error) {
      FinishCalculation(token, () => ShowError(result.error));
      return;
    }

    // The previous graph belongs to the previous result.
    HideGraph();
    await ShowResult(result, seconds);
    g_ctl.lblDetail.textContent = `${request.method}  ${seconds.toFixed(3)} s`;
    if (!live()) return;
    if (result.plot) {
      SetStatus(STATUS.graph);
      try {
        ShowGraph(await worker.call("graph", {plot: result.plot}));
      } catch (error) {
        if (!live()) return;
        console.error("graph:", error);
      }
    }
    FinishCalculation(token);
  }

  function FinishCalculation(token, then) {
    if (token !== g_app.nToken) return;
    g_app.tmrCalc = null;
    if (then) then();
    SetBusy(false);
    SetStatus(STATUS.ready);
  }

  function OnCalculate() {
    if (g_app.bBusy) return;
    const request = ReadRequest();
    const token = ++g_app.nToken;
    SetBusy(true);
    ClearError();
    // Before the engine is ready the press is queued: RunCalculation() waits for it,
    // and the status shows the loading step the worker is on.
    const active = pool.active;
    SetStatus(active.isReady ? STATUS.calculating : active.lastProgress || STATUS.python);
    RunCalculation(token, request).catch((error) => {
      if (token !== g_app.nToken || error instanceof StoppedError) return;
      // web_api catches Python errors, so a thrown failure means the worker
      // itself is in trouble (say out of memory): replace it.
      pool.promote();
      FinishCalculation(token, () => ShowError(error.message));
    });
  }

  function OnCancel() {
    if (!g_app.bBusy) return;
    g_app.nToken++;
    g_app.tmrCalc = null;
    pool.promote();
    SetBusy(false);
    SetStatus(STATUS.cancelled);
  }

  function OnReset() {
    if (g_app.bBusy) OnCancel();
    for (const field of Object.values(g_mapFields)) {
      field.setValue("", {silenceNotifications: true});
    }
    g_ctl.cboMethod.value = AUTO;
    ShowOptions(false);
    ClearError();
    HideGraph();
    g_ctl.lblDetail.textContent = "";
    ClearOutput();
    if (pool.active.isReady) SetStatus(STATUS.ready);
  }

  // ---- inputs -------------------------------------------------------------

  function InitToolbar() {
    let edtActive = g_mapFields.function;
    g_ctl.cmdReset.addEventListener("click", () => { edtActive = g_mapFields.function; });
    for (const edtMath of Object.values(g_mapFields)) {
      edtMath.addEventListener("focusin", () => { edtActive = edtMath; });
    }
    for (const btnKey of document.querySelectorAll("[data-math]")) {
      btnKey.addEventListener("mousedown", (evt) => evt.preventDefault());
      btnKey.addEventListener("click", () => {
        edtActive.focus();
        let szFormula = btnKey.dataset.math;
        if (szFormula === "#@^2") {
          if (!edtActive.getValue()) szFormula = "x^2";
          else if (!edtActive.selectionIsCollapsed) szFormula = "\\left(#0\\right)^2";
        }
        edtActive.insert(szFormula, {
          format: "latex", insertionMode: "replaceSelection", selectionMode: "placeholder",
        });
      });
    }
    const dlgHelp = $("help-dialog");
    $("help").addEventListener("click", () => dlgHelp.showModal());
    const btnSize = $("expand");
    const szExpand = btnSize.title;
    btnSize.addEventListener("click", () => {
      const bFull = document.body.classList.toggle("maximized");
      btnSize.title = bFull ? btnSize.dataset.restore : szExpand;
      btnSize.setAttribute("aria-label", btnSize.title);
      btnSize.setAttribute("aria-pressed", String(bFull));
    });
  }

  function InitFields() {
    for (const field of Object.values(g_mapFields)) {
      field.mathVirtualKeyboardPolicy = "auto";
      field.setAttribute("aria-label", field.closest(".field").querySelector("label").textContent);
      // MathLive turns "in" into the "element of" sign, so "inf" became "∈ f".
      // Here "inf" means infinity, as in the desktop editor.
      field.inlineShortcuts = {...field.inlineShortcuts, inf: "\\infty"};
      field.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          OnCalculate();
        }
      });
    }
  }

  function ShowOptions(open) {
    g_ctl.pnlOptions.hidden = !open;
    g_ctl.cmdOptions.setAttribute("aria-expanded", String(open));
  }

  function FillCombo(select, items) {
    select.replaceChildren(
      ...items.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      })
    );
  }

  function LoadExample(row) {
    for (const id of FIELD_IDS) {
      g_mapFields[id].setValue(row[id] || "", {format: "ascii-math", silenceNotifications: true});
    }
    const method = row.method || AUTO;
    g_ctl.cboMethod.value = method;
    if (method !== AUTO) ShowOptions(true);
  }

  function OnReady(info) {
    g_app.pInfo = info;
    FillCombo(
      g_ctl.cboMethod,
      info.methods.map((name) => [name, name])
    );
    const method = g_app.szSavedMethod;
    g_app.szSavedMethod = null;
    if (method && info.methods.includes(method)) {
      g_ctl.cboMethod.value = method;
      if (method !== AUTO) ShowOptions(true);
    }
    g_ctl.cboMethod.disabled = false;
    g_app.aExamples = info.examples;
    FillCombo(g_ctl.cboExamples, [
      ["", "Examples…"],
      ...info.examples.map((row, index) => [String(index), row.label]),
    ]);
    g_ctl.cboExamples.disabled = false;
    if (!g_app.bBusy) {
      SetStatus(STATUS.ready);
      ClearOutput();
    }
  }

  // ---- updates ------------------------------------------------------------

  // Keeps the four fields (as MathLive values) and the method for the reload.
  function SaveInputs() {
    const method = g_app.pInfo ? g_ctl.cboMethod.value : g_app.szSavedMethod;
    const saved = {method: method || AUTO, fields: {}};
    for (const id of FIELD_IDS) saved.fields[id] = g_mapFields[id].getValue();
    try {
      sessionStorage.setItem(UPDATE_KEY, JSON.stringify(saved));
    } catch (error) {
      // Storage may be unavailable (a private window, say); the reload still happens.
    }
  }

  // Puts back what SaveInputs kept, once, without calculating.
  function RestoreInputs() {
    let saved = null;
    try {
      saved = JSON.parse(sessionStorage.getItem(UPDATE_KEY) || "null");
      sessionStorage.removeItem(UPDATE_KEY);
    } catch (error) {
      return;
    }
    if (!saved || typeof saved.fields !== "object") return;
    for (const id of FIELD_IDS) {
      g_mapFields[id].setValue(String(saved.fields[id] || ""), {silenceNotifications: true});
    }
    g_app.szSavedMethod = saved.method || AUTO;
  }

  g_ctl.cmdCalculate.addEventListener("click", OnCalculate);
  g_ctl.cmdCancel.addEventListener("click", OnCancel);
  g_ctl.cmdReset.addEventListener("click", OnReset);
  g_ctl.cmdOptions.addEventListener("click", () => ShowOptions(g_ctl.pnlOptions.hidden));
  g_ctl.cboExamples.addEventListener("change", () => {
    const row = g_app.aExamples[Number(g_ctl.cboExamples.value)];
    if (g_ctl.cboExamples.value !== "" && row) LoadExample(row);
    g_ctl.cboExamples.value = "";
  });

  InitFields();
  InitToolbar();
  RestoreInputs();
  SetBusy(false);
  SetStatus(STATUS.python);

  const pool = new WorkerPool(OnProgress);
  // Follows a promotion, in case Calculate was cancelled while the first worker loaded.
  pool.whenReady().then((worker) => OnReady(worker.info), OnFailed);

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
    g_app.fnOnIdle = () => {
      if (!updated || reloaded || g_app.bBusy) return;
      reloaded = true;
      SaveInputs();
      location.reload();
    };
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!hadController) return;
      updated = true;
      g_app.fnOnIdle();
    });
    navigator.serviceWorker.register("sw.js", {updateViaCache: "none"}).catch(() => {});
  }

  fetch("version.json")
    .then((response) => (response.ok ? response.json() : null))
    .then((data) => {
      if (data && data.version) g_ctl.lblVersion.textContent = `Integral Calculator v${data.version}`;
    })
    .catch(() => {});
})();
