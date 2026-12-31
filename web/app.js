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
    steps: "Working out the steps…",
    fricas: "Loading FriCAS…",
    cancelled: "Cancelled",
  };
  const AUTO = "Auto";
  const THEME = "Classic";
  // The exact or improper attempt's calculation time, in ms. Tests lower it
  // with ?exactLimit=N (seconds), honoured on a local test server only.
  const COMPARE_LIMIT_MS = 40_000;
  // Other derivations after the answer, and one that took too long to come with it.
  const OTHERS_LIMIT_MS = 3_000;
  const LESSON_LIMIT_MS = 30_000;
  const FRICAS_LIMIT_MS = 15_000;
  // The worker's answer when FriCAS would have to be loaded first.
  const NOT_LOADED = "not loaded";
  const EXACT_LIMIT_MS = (() => {
    const desktop = 8_000;
    if (!["localhost", "127.0.0.1"].includes(location.hostname)) return desktop;
    const seconds = Number(new URLSearchParams(location.search).get("exactLimit"));
    return seconds > 0 ? seconds * 1000 : desktop;
  })();
  const TIMED_OUT = Symbol("timed out");
  // Phones and small-memory devices keep one Pyodide worker, not a warm spare:
  // two full instances can get the tab killed (iOS Safari in particular).
  const LEAN =
    window.matchMedia("(pointer: coarse)").matches || (navigator.deviceMemory || 8) <= 4;
  const FIELD_IDS = ["upper", "lower", "function", "variable", "parameters"];
  // The inputs kept across the reload that brings in a new version.
  const UPDATE_KEY = "studio-update-inputs";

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
      this.worker = compute.open("integral", "worker.js");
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
      this.active = null;
    }

    start() {
      if (this.active) return;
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
        .then(() => worker.call("preload", {fricas: !LEAN}).catch(() => {}))
        .then(() => {
          if (LEAN || this.shared || worker !== this.active || this.spare) return;
          const spare = this.spawn();
          this.spare = spare;
          return spare.ready.then(() => spare.call("preload", {fricas: true}));
        })
        .catch(() => {});
    }

    // After Canvas opens, reserve the spare worker's memory for the sheet.
    shareMemory() {
      this.shared = true;
      if (!this.spare || this.spare.estimating) return;
      this.spare.terminate();
      this.spare = null;
    }

    promote() {
      this.active.terminate();
      if (this.spare?.estimating) {
        this.spare.terminate();
        this.spare = null;
      }
      this.active = this.spare || this.spawn();
      this.spare = null;
      this.warm(this.active);
    }

    // The active worker once it is ready, following any promotion meanwhile.
    // An active worker that failed to start is replaced once before giving up.
    async whenReady() {
      this.start();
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
    // The inputs of the shown result; null when there is none.
    szCalculated: null,
    // A parameter changed during a calculation: start again when it ends.
    bAgain: false,
    // What still runs after the answer: "check" (FriCAS), "lesson" or "others" (derivations).
    szExtra: "",
    // The worker in which FriCAS checks the shown answer after the calculation has ended.
    wrkCheck: null,
    // Called whenever a calculation ends (see the service worker below).
    fnOnIdle: () => {},
  };

  function SetStatus(text) {
    g_ctl.lblStatus.textContent = text;
  }

  function SetBusy(busy) {
    g_app.bBusy = busy;
    $("compare").disabled = busy || !g_app.pInfo;
    document.body.dataset.busy = String(busy);
    g_ctl.cmdCalculate.disabled = busy;
    g_ctl.cmdCancel.hidden = !busy;
    if (busy) return;
    g_app.fnOnIdle();
    FollowLetters();
    if (g_app.bAgain) {
      g_app.bAgain = false;
      OnCalculate();
    }
  }

  function OnProgress(text) {
    // Before the first ready the loading steps show; later only during a calculation.
    if (g_app.bBusy || !g_app.pInfo) SetStatus(text);
    const clock = g_app.tmrCalc;
    if (!clock) return;
    if (text === STATUS.numerical || text === STATUS.fricas) clock.pause();
    else if (text === STATUS.calculating) clock.resume();
  }

  function OnFailed(error) {
    $("retry-integral").hidden = false;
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

  // ---- an outdated result -------------------------------------------------

  // The inputs and the way to solve as one text, to compare with the shown result's.
  function InputsText() {
    const {method, engine, delta} = ReadRequest();
    const fields = FIELD_IDS.map((id) => FieldText.read(g_mapFields[id]).replace(/\s+/g, ""));
    // An engine counts only for Auto, and a step only for the rules that have one.
    const way = method === AUTO ? engine : g_app.pInfo?.fixed.includes(method) ? delta : "";
    return [...fields, method, way].join("\n");
  }

  function CheckStale() {
    const stale = g_app.szCalculated !== null && g_app.szCalculated !== InputsText();
    studio.stale(stale);
    plotView.stale(stale);
    for (const frame of [g_ctl.frmSummary, g_ctl.frmSteps]) {
      const workspace = frame.contentWindow && frame.contentWindow.resultWorkspace;
      if (workspace) workspace.setStale(stale);
    }
  }

  function ClearOutput() {
    studio.clear();
    g_app.szCalculated = null;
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
    plotView.set(null);
    g_ctl.imgGraph.hidden = true;
    g_ctl.imgGraph.removeAttribute("src");
  }

  function ShowGraph(data, result) {
    const svg = data?.svg;
    if (!svg) {
      HideGraph();
      return;
    }
    g_ctl.imgGraph.hidden = false;
    const total = result.decimal ? Number(result.decimal) : NaN;
    plotView.set(data, total, result.variable || "x", (id, choice) => {
      if (g_app.bBusy || InputsText() !== g_app.szCalculated) return;
      if (choice.mirror) {
        const other = g_mapFields[id === "lower" ? "upper" : "lower"].getValue("latex");
        SetFieldText(g_mapFields[id], "-\\left(" + other + "\\right)", "latex");
      } else SetFieldText(g_mapFields[id], choice.text, "ascii-math");
      CheckStale();
      FollowLetters();
      OnCalculate();
    }, viewport => pool.active.call("graph", {plot:result.plot, variable:result.variable, viewport}));
  }

  function ShowResult(payload, seconds) {
    const model = {...payload.model, methods: payload.methods || [], elapsed: seconds};
    // The desktop fills the steps in after the summary; here they come together.
    if (model.steps_state === "loading") {
      model.steps = payload.steps || [];
      if (model.steps.length) model.steps_state = "available";
      else if (!payload.lesson_pending) model.steps_state = "unavailable";
    }
    return RenderOutput({model, labels: payload.labels, theme: payload.theme || THEME});
  }

  // ---- calculating --------------------------------------------------------

  function ReadRequest() {
    const value = (id) => FieldText.read(g_mapFields[id]);
    return {
      function: value("function"),
      parameters: value("parameters"),
      variable: value("variable"),
      remembered: g_mapRemembered,
      lower: value("lower"),
      upper: value("upper"),
      method: g_ctl.cboMethod.value || AUTO,
      engine: $("engine").value,
      delta: $("delta").value.trim(),
      // Named in the timeout message, as the desktop names its own limit.
      limit_seconds: EXACT_LIMIT_MS / 1000,
      // The answer comes first; steps that take longer follow it.
      steps_later: true,
    };
  }

  function CallWithLimit(worker, method, args, clock, limit) {
    return new Promise((resolve, reject) => {
      const stopTimer = ClockTimer(clock, limit, () => resolve(TIMED_OUT));
      worker.call(method, args).then(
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

  function ShowComparison(data) {
    const panel = $("comparison");
    const title = document.createElement("h2");
    title.textContent = data.title;
    const summary = document.createElement("p");
    summary.textContent = data.summary;
    const table = document.createElement("table");
    for (const values of [data.columns, ...data.rows]) {
      const row = table.insertRow();
      for (const text of values) {
        const cell = document.createElement(values === data.columns ? "th" : "td");
        cell.textContent = text;
        row.appendChild(cell);
      }
    }
    panel.replaceChildren(title, summary, table);
    panel.hidden = false;
  }

  async function RunCalculation(token, request, compare) {
    const snapshot = studio.snapshot();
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
    if (started.parameters) {
      SetParameters(started.parameters);
      snapshot.fields.parameters = g_mapFields.parameters.getValue();
      snapshot.label = studio.label(request, ReadRequest().parameters);
    }
    const calculated = InputsText();
    if (started.error) {
      FinishCalculation(token, () => ShowError(started.error));
      return;
    }

    if (compare) {
      const data = await CallWithLimit(worker, "compare", started, clock, COMPARE_LIMIT_MS);
      if (!live()) return;
      clock.stop();
      if (data === TIMED_OUT) {
        pool.promote();
        FinishCalculation(token, () => ShowError("Comparison timed out."));
      } else {
        FinishCalculation(token, () => data.error ? ShowError(data.error) : ShowComparison(data));
      }
      return;
    }
    let result;
    if (started.needs_exact) {
      // Use an idle spare for a provisional value. A phone keeps one worker.
      let searching = true;
      const timer = setTimeout(async () => {
        const spare = pool.spare;
        if (!live() || !spare?.isReady || spare.pending.size ||
            request.engine !== "auto" || !started.context.lower) return;
        try {
          spare.estimating = true;
          const estimate = await spare.call("fallback", started);
          if (!live() || !searching || !estimate.model?.result?.latex) return;
          estimate.model.exact = {text: "Looking for an exact form…"};
          estimate.model.steps_state = "loading";
          HideGraph();
          await RenderOutput({...estimate, model: {...estimate.model, elapsed: null}});
        } catch {
          // The active calculation still owns the final result.
        } finally {
          spare.estimating = false;
        }
      }, 500);
      try {
        result = await CallWithLimit(worker, "exact", started, clock, EXACT_LIMIT_MS);
      } finally {
        searching = false;
        clearTimeout(timer);
      }
      if (!live()) return;
      if (result === TIMED_OUT && request.engine !== "auto") {
        clock.stop();
        pool.promote();
        FinishCalculation(token, () => ShowError("The selected engine timed out."));
        return;
      }
      if (result === TIMED_OUT && started.timeout_error) {
        // An indefinite integral has no numerical value: the desktop shows its
        // timeout error, so the page does too.
        // The calculator's own rules stop by themselves, so they get one try first.
        clock.pause();
        pool.promote();
        worker = await ReadyWorker(clock);
        if (!live()) return;
        clock.resume();
        const args = {context: started.context, path: started.path, final: true};
        result = await CallWithLimit(worker, "fallback", args, clock, 8000);
        if (!live()) return;
        if (result === TIMED_OUT || result.error) {
          clock.stop();
          if (result === TIMED_OUT) pool.promote();
          FinishCalculation(token, () => ShowError(started.timeout_error));
          return;
        }
      }
      if (result === TIMED_OUT) {
        clock.pause();
        pool.promote();
        worker = await ReadyWorker(clock);
        if (!live()) return;
        SetStatus(STATUS.calculating);
        clock.resume();
        const args = {context: started.context, path: started.path};
        result = await CallWithLimit(worker, "fallback", {...args, final: true}, clock, 8000);
        if (!live()) return;
        if (result === TIMED_OUT) {
          // A rule can wait for SymPy without end: then only the number is asked for.
          clock.pause();
          pool.promote();
          worker = await ReadyWorker(clock);
          if (!live()) return;
          clock.resume();
          result = await worker.call("fallback", args);
        }
      }
    } else {
      result = await worker.call("numerical", {context: started.context, method: request.method});
    }
    if (!live()) return;
    if (result.candidate) {
      const args = {context: started.context, candidate: result.candidate};
      const identified = await CallWithLimit(worker, "recognize", args, clock, 6000);
      if (!live()) return;
      if (identified === TIMED_OUT) {
        clock.pause();
        pool.promote();
        worker = await ReadyWorker(clock);
        if (!live()) return;
        clock.resume();
      } else if (identified) {
        Object.assign(result, identified);
      }
    }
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
    if (!live()) return;
    studio.result(snapshot, result);
    g_app.szCalculated = calculated;
    CheckStale();
    const name = request.method === AUTO && request.engine !== "auto"
      ? $("engine").selectedOptions[0].text : request.method;
    g_ctl.lblDetail.textContent = `${name}  ${seconds.toFixed(3)} s`;
    if (!live()) return;
    if (result.plot) {
      SetStatus(STATUS.graph);
      try {
        const data = await worker.call("graph", {
          plot: result.plot, variable: result.variable, total: result.decimal || undefined,
        });
        if (live()) ShowGraph(data, result);
      } catch (error) {
        if (!live()) return;
        console.error("graph:", error);
      }
    }
    // FriCAS works a definite integral out as well. When it has still to be loaded, the
    // page does not wait for it: see the end of this function.
    const check = {worker, token, context: started.context, snapshot, result, seconds};
    const checks = live() && started.needs_exact && request.engine === "auto"
      && Boolean(started.context.lower);
    let later = false;
    if (checks) {
      // The answer is there: Cancel stops only the check, and Calculate may go on.
      g_app.szExtra = "check";
      g_ctl.cmdCalculate.disabled = false;
      later = !(await CheckWithFricas(check, false));
      if (!live()) return;
      g_app.szExtra = "";
      g_ctl.cmdCalculate.disabled = true;
    }
    if (!live()) return;
    // Alternative derivations have a separate budget. Keep the primary answer
    // and graph even if an alternative stalls in the symbolic library.
    const stages = !result.can_extend ? [] : result.lesson_pending ? ["lesson", "others"] : ["others"];
    let slow = false;
    for (const stage of stages) {
      // Other ways take at least as long as the first: after a slow one there is no time.
      if (!live() || worker.stopped || slow) break;
      const extraClock = new Clock();
      const lesson = stage === "lesson";
      extraClock.resume();
      g_app.szExtra = stage;
      if (lesson) {
        SetStatus(STATUS.steps);
        // It can take a while: a new calculation may start meanwhile.
        g_ctl.cmdCalculate.disabled = false;
      }
      try {
        const limit = lesson ? LESSON_LIMIT_MS : OTHERS_LIMIT_MS;
        const methods = await CallWithLimit(worker, "alternatives", {lesson}, extraClock, limit);
        if (!live()) return;
        if (methods === TIMED_OUT) {
          pool.promote();
        } else if (methods.length > result.methods.length
          || lesson && methods[0]?.steps.length > result.steps.length) {
          Object.assign(result, {methods, steps: methods[0].steps});
          const frame = await FrameReady(g_ctl.frmSteps);
          if (!live()) return;
          const data = frame.snapshot();
          const chosen = data.model.methods[data.model.method_index || 0]?.label;
          data.model.methods = methods;
          data.model.method_index = Math.max(0, methods.findIndex(item => item.label === chosen));
          Object.assign(data.model, {steps: methods[0].steps, steps_state: "available"});
          frame.setData(data);
          CheckStale();
        }
      } catch (error) {
        if (!live()) return;
        console.warn("Alternative methods unavailable", error);
      } finally {
        slow = extraClock.stop() * 1000 > OTHERS_LIMIT_MS;
        if (live()) {
          g_app.szExtra = "";
          if (lesson) g_ctl.cmdCalculate.disabled = true;
        }
      }
    }
    if (live()) NoMoreSteps();
    FinishCalculation(token);
    if (!later || !live()) return;
    // The search for other ways may have cost the worker; any other can check the answer.
    try {
      check.worker = await pool.whenReady();
    } catch {
      if (live()) NoCheck();
      return;
    }
    if (live()) CheckWithFricas(check, true);
  }

  // The check was stopped, so its row says nothing.
  function NoCheck() {
    const workspace = g_ctl.frmSummary.contentWindow?.resultWorkspace;
    const data = workspace?.snapshot();
    if (data?.model.fricas_check?.state !== "checking") return;
    delete data.model.fricas_check;
    workspace.setData(data);
    CheckStale();
  }

  // Nobody looks for the steps any more: say so where they were still expected.
  function NoMoreSteps() {
    const workspace = g_ctl.frmSteps.contentWindow?.resultWorkspace;
    const data = workspace?.snapshot();
    if (data?.model.steps_state !== "loading") return;
    data.model.steps_state = "unavailable";
    workspace.setData(data);
    CheckStale();
  }

  // Shows what FriCAS says about the answer. False when it is not loaded and `wait` is not set.
  async function CheckWithFricas({worker, token, context, snapshot, result, seconds}, wait) {
    const live = () => token === g_app.nToken;
    const show = async (check) => {
      result.model.fricas_check = check;
      const frame = await FrameReady(g_ctl.frmSummary);
      if (!live()) return;
      const data = frame.snapshot();
      if (check) data.model.fricas_check = check;
      else delete data.model.fricas_check;
      frame.setData(data);
      CheckStale();
    };
    const clock = new Clock();
    try {
      await show({state: "checking"});
      if (wait) await worker.call("fricas-load");
      if (!live()) return true;
      if (wait) g_app.wrkCheck = worker;
      clock.resume();
      const said = await CallWithLimit(
        worker, "fricas", {context, shown: result.shown}, clock, FRICAS_LIMIT_MS);
      if (said === NOT_LOADED) return false;
      if (!live()) return true;
      if (said === TIMED_OUT) {
        pool.promote();
        await show({state: "timeout"});
        return true;
      }
      if (said?.fills) {
        // The answer was only a number; FriCAS has the exact value.
        const {result: filled, ...found} = said;
        Object.assign(result, filled, {candidate: null});
        result.model.fricas_check = found;
        await ShowResult(result, seconds);
        if (live()) studio.result(snapshot, result);
        if (live()) CheckStale();
      } else await show(said);
    } catch (error) {
      if (!live() || error instanceof StoppedError) return true;
      console.warn("FriCAS:", error);
      await show(null);
    } finally {
      clock.stop();
      if (g_app.wrkCheck === worker) g_app.wrkCheck = null;
    }
    return true;
  }

  function FinishCalculation(token, then) {
    if (token !== g_app.nToken) return;
    g_app.tmrCalc = null;
    if (then) then();
    SetBusy(false);
    SetStatus(STATUS.ready);
  }

  function OnCalculate() {
    StartCalculation(false);
  }

  function StartCalculation(compare) {
    if (AnswerIsThere()) StopExtra();
    if (g_app.bBusy) return;
    $("comparison").hidden = true;
    const request = ReadRequest();
    const token = ++g_app.nToken;
    // A check that is still running would hold up the new calculation.
    if (g_app.wrkCheck && g_app.wrkCheck === pool.active) pool.promote();
    g_app.wrkCheck = null;
    SetBusy(true);
    ClearError();
    // Before the engine is ready the press is queued: RunCalculation() waits for it,
    // and the status shows the loading step the worker is on.
    const active = pool.active;
    SetStatus(active.isReady ? STATUS.calculating : active.lastProgress || STATUS.python);
    RunCalculation(token, request, compare).catch((error) => {
      if (token !== g_app.nToken || error instanceof StoppedError) return;
      // web_api catches Python errors, so a thrown failure means the worker
      // itself is in trouble (say out of memory): replace it.
      pool.promote();
      FinishCalculation(token, () => ShowError(error.message));
    });
  }

  // Only something that can take long is left, and a new calculation may stop it.
  const AnswerIsThere = () => ["check", "lesson"].includes(g_app.szExtra);

  // The answer is there and only its check or derivations are still running.
  function StopExtra() {
    g_app.nToken++;
    g_app.szExtra = "";
    pool.promote();
    NoMoreSteps();
    NoCheck();
    SetStatus(STATUS.ready);
    SetBusy(false);
  }

  function OnCancel() {
    if (!g_app.bBusy) return;
    if (g_app.szExtra) {
      StopExtra();
      return;
    }
    g_app.nToken++;
    g_app.tmrCalc = null;
    pool.promote();
    SetBusy(false);
    ClearOutput();
    HideGraph();
    SetStatus(STATUS.cancelled);
  }

  // Before other inputs take the place of these. A check of the shown answer goes on after
  // the calculation has ended, and must not bring that answer back.
  function StopAll() {
    if (g_app.bBusy) {
      OnCancel();
      return;
    }
    g_app.nToken++;
    if (g_app.wrkCheck && g_app.wrkCheck === pool.active) pool.promote();
    g_app.wrkCheck = null;
  }

  function OnReset() {
    studio.backup();
    StopAll();
    for (const [id, field] of Object.entries(g_mapFields)) {
      SetFieldText(field, id === "variable" ? "x" : "");
    }
    for (const name of Object.keys(g_mapRemembered)) delete g_mapRemembered[name];
    SetParameters([]);
    g_ctl.cboMethod.value = AUTO;
    $("comparison").hidden = true;
    ResetOptions();
    ShowOptions(false);
    ClearError();
    HideGraph();
    g_ctl.lblDetail.textContent = "";
    ClearOutput();
    if (pool.active?.isReady) SetStatus(STATUS.ready);
  }

  // ---- parameters ---------------------------------------------------------

  // The value each letter had, so that it comes back with the letter.
  const g_mapRemembered = {};
  // The slider's range for each letter, kept while the page is open.
  const g_mapRanges = {};
  let lettersTimer;
  let lettersId = 0;

  const ShortNumber = (value) => String(Number(value.toPrecision(6)));

  // A background refresh must not replace a parameter being edited.
  function cancelLetterRefresh() {
    clearTimeout(lettersTimer);
    lettersId++;
  }

  // Asks the engine for the letters in the function, once typing pauses.
  function FollowLetters() {
    clearTimeout(lettersTimer);
    const id = ++lettersId;
    lettersTimer = setTimeout(async () => {
      if (!pool.active?.isReady || g_app.bBusy) return;  // SetBusy and OnReady ask again.
      try {
        const rows = await pool.active.call("letters", {request: ReadRequest()});
        if (id === lettersId && rows) SetParameters(rows);
      } catch {
        // A cancelled calculation can replace the worker meanwhile.
      }
    }, 400);
  }

  // The rows, and the same values as text in the hidden field.
  function SetParameters(rows) {
    for (const {name, text} of rows) g_mapRemembered[name] = text;
    const panel = $("parameter-rows");
    const old = new Map([...panel.children].map((row) => [row.dataset.name, row]));
    panel.replaceChildren(...rows.map((item) => {
      const row = old.get(item.name) || NewRow(item.name);
      row.fnShow(item.text, item.value);
      return row;
    }));
    SetFieldText(
      g_mapFields.parameters, rows.map(({name, text}) => `${name}=${text}`).join(", "), "ascii-math");
    CheckStale();
  }

  // Keep only the newest slider position while the worker samples the previous
  // one. A late preview must not replace a finished answer, edit or reset.
  let nextPreview = null, sampling = false;
  async function PreviewParameter(label) {
    if (g_app.bBusy || g_ctl.imgGraph.hidden || !pool.active?.isReady) return;
    nextPreview = {label, token:g_app.nToken, signature:InputsText(), request:ReadRequest()};
    if (sampling) return;
    sampling = true;
    try {
      while (nextPreview) {
        const item = nextPreview;
        nextPreview = null;
        if (g_app.bBusy || item.token !== g_app.nToken) continue;
        const curve = await pool.active.call("graph-preview", {request:item.request});
        if (!nextPreview && item.token === g_app.nToken && item.signature === InputsText() && !g_app.bBusy) {
          plotView.showParameter(curve, item.label);
        }
      }
    } catch {
      // Cancelling a calculation may retire this worker.
    } finally {
      sampling = false;
    }
  }

  function NewRow(name) {
    const row = document.createElement("div");
    row.className = "parameter-row";
    row.dataset.name = name;
    const input = (type, className, label) => {
      const element = document.createElement("input");
      element.type = type;
      element.className = className;
      element.setAttribute("aria-label", label);
      if (type === "text") {
        element.autocomplete = "off";
        element.spellcheck = false;
      }
      return element;
    };
    const caption = document.createElement("label");
    caption.textContent = `${name} =`;
    const value = input("text", "value", `Value of ${name}`);
    const low = input("text", "limit low", `Smallest ${name} on the slider`);
    const slider = input("range", "", `Slider for ${name}`);
    const high = input("text", "limit high", `Largest ${name} on the slider`);
    value.id = `parameter-${name}`;
    caption.htmlFor = value.id;
    slider.step = "any";
    row.append(caption, value, low, slider, high);
    let shown = "";
    let number = 1;

    const place = () => {
      const range = g_mapRanges[name] ||= {low: number - 5, high: number + 5};
      range.low = Math.min(range.low, number);
      range.high = Math.max(range.high, number);
      slider.min = range.low;
      slider.max = range.high;
      slider.value = number;
      low.value = ShortNumber(range.low);
      high.value = ShortNumber(range.high);
    };
    row.fnShow = (text, exact) => {
      shown = text;
      value.value = text;
      // Python's None arrives as undefined.
      if (exact != null) number = exact;
      place();
    };
    // A typed value may be exact: pi, sqrt(2), 1/3.
    const typed = async () => {
      const text = value.value.trim();
      if (text === shown) return;
      const good = shown;
      if (!text || !pool.active?.isReady) {
        value.value = good;
        return;
      }
      Remember(name, text);
      let rows = null;
      try {
        rows = await pool.active.call("letters", {request: ReadRequest()});
      } catch {
        // The worker was replaced; the old value stays.
      }
      const found = rows && rows.find((item) => item.name === name);
      if (!found || found.value == null) {
        Remember(name, good);
        value.value = good;
        return;
      }
      SetParameters(rows);
      Recalculate();
    };
    value.addEventListener("input", cancelLetterRefresh);
    value.addEventListener("change", typed);
    value.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      value.blur();
    });
    slider.addEventListener("input", () => {
      number = Number(slider.value);
      const range = g_mapRanges[name];
      // Do not rebuild the slider row under a held pointer.
      cancelLetterRefresh();
      const choice = plotTools.snap(number, range.high - range.low);
      shown = value.value = choice.text;
      Remember(name, shown);
      CheckStale();
      PreviewParameter(name + " = " + shown);
    });
    slider.addEventListener("change", () => {
      nextPreview = null;
      Recalculate();
    });
    for (const box of [low, high]) {
      box.addEventListener("change", () => {
        const [from, to] = [Number(low.value), Number(high.value)];
        if (Number.isFinite(from) && Number.isFinite(to) && from < to) {
          g_mapRanges[name] = {low: from, high: to};
        }
        place();
      });
    }
    return row;
  }

  // Writes one value into the hidden text field.
  function Remember(name, text) {
    g_mapRemembered[name] = text;
    const names = [...$("parameter-rows").children].map((row) => row.dataset.name);
    SetFieldText(
      g_mapFields.parameters, names.map((item) => `${item}=${g_mapRemembered[item]}`).join(", "),
      "ascii-math");
  }

  // A new value gives a new result, once there is a result to replace.
  function Recalculate() {
    if (g_app.bBusy) {
      g_app.bAgain = true;
      // Other derivations are soon done; a long one must not hold up a new value.
      if (AnswerIsThere()) StopExtra();
    } else if (g_app.szCalculated !== null) OnCalculate();
  }

  // ---- inputs -------------------------------------------------------------

  const INVERSE_NAMES = Object.fromEntries(
    ["asin", "acos", "atan", "asec", "acsc", "acot", "asinh", "acosh", "atanh", "acoth"]
      .map((name) => [name, `\\operatorname{${name}}`]));

  // For sin(x)^2 and "/", MathLive puts only (x)^2 over the bar, so the editor
  // would show and read sin of a fraction. Select the function as well.
  const FUNCTION_BEFORE = new RegExp(
    String.raw`^\\(sin|cos|tan|sec|csc|cot|arcsin|arccos|arctan|arcsec|arccsc|arccot|sinh|cosh|tanh|`
    + String.raw`sech|csch|coth|arsinh|arcosh|artanh|ln|log|exp|max|min)`
    + String.raw`(\^(\{[^{}]*\}|.))?\s*\\left\((.*)\\right\)(\^(\{[^{}]*\}|.))?$`, "s");

  function SelectFunctionBefore(field) {
    if (!field.selectionIsCollapsed) return false;
    const end = field.position;
    // Positions inside another bracket, exponent or fraction have a different depth.
    const depthAt = (position) => field.getElementInfo(position).depth;
    const level = depthAt(end);
    for (let from = end - 1; from >= 0 && depthAt(from) >= level; from -= 1) {
      if (depthAt(from) > level) continue;
      const match = FUNCTION_BEFORE.exec(field.getValue(from, end, "latex"));
      if (!match) continue;
      // The bracket that closes last must be the one that opened first.
      let depth = 0;
      const crossed = [...match[4].matchAll(/\\(left|right)(?![a-z])/g)]
        .some(([, side]) => (depth += side === "left" ? 1 : -1) < 0);
      if (crossed || depth !== 0) continue;
      field.selection = {ranges: [[from, end]], direction: "forward"};
      return true;
    }
    return false;
  }

  // MathLive remembers the last keys for its shortcuts. After sin(x)/x and Reset,
  // typing x read "xx" as a times sign and brought the old formula back.
  // A move command makes it forget them.
  function SetFieldText(field, text, format) {
    const latex = format === "ascii-math" ? FieldText.show(text) : text;
    field.setValue(latex, {silenceNotifications: true});
    field.executeCommand("moveToMathfieldEnd");
  }

  const g_mapDigitBefore = new WeakMap();

  // MathLive leaves the exponent after its first digit, so x^10 became x^1 times 0.
  // A digit typed straight after such a digit goes on in the exponent.
  function ExtendExponent(event) {
    const field = event.currentTarget;
    const digit = /^[0-9]$/.test(event.key) && !(event.ctrlKey || event.metaKey || event.altKey);
    const follows = g_mapDigitBefore.get(field);
    g_mapDigitBefore.set(field, digit);
    if (!digit || !follows || !field.selectionIsCollapsed) return;
    const end = field.position;
    const before = field.getElementInfo(end);
    if (!before || !/^\^(\{[0-9]+\}|[0-9])$/.test(before.latex || "")) return;
    event.preventDefault();
    event.stopPropagation();
    field.position = end - 1;
    field.insert(event.key, {format: "latex", selectionMode: "after"});
    field.position = end + 1;
  }

  function DivideByTyping(event) {
    const field = event.currentTarget;
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    if (!SelectFunctionBefore(field)) return;
    event.preventDefault();
    event.stopPropagation();
    field.insert("\\frac{#@}{#?}", {
      format: "latex", insertionMode: "replaceSelection", selectionMode: "placeholder",
    });
  }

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
        if (szFormula.startsWith("\\frac{#@}")) SelectFunctionBefore(edtActive);
        edtActive.insert(szFormula, {
          format: "latex", insertionMode: "replaceSelection", selectionMode: "placeholder",
        });
      });
    }
    const dlgHelp = $("help-dialog");
    $("help").addEventListener("click", () => dlgHelp.showModal());
  }

  function InitFields() {
    for (const field of Object.values(g_mapFields)) {
      field.mathVirtualKeyboardPolicy = "auto";
      field.setAttribute("aria-label", field.closest(".field").querySelector("label").textContent);
      // MathLive turns "in" into the "element of" sign, so "inf" became "∈ f".
      // Here "inf" means infinity, as in the desktop editor.
      // It also turns floor, ceil and mod into signs whose brackets take in too much.
      field.inlineShortcuts = {
        ...field.inlineShortcuts,
        inf: "\\infty",
        // The default asks for a base, so log(x) became the logarithm with base (x).
        log: "\\log",
        floor: "\\operatorname{floor}",
        ceil: "\\operatorname{ceil}",
        mod: "\\operatorname{mod}",
        // Without these, atan(x) is read as a·tan(x).
        ...INVERSE_NAMES,
      };
      field.addEventListener("keydown", DivideByTyping, {capture: true});
      field.addEventListener("keydown", ExtendExponent, {capture: true});
      field.addEventListener("pointerdown", () => g_mapDigitBefore.set(field, false));
      field.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          OnCalculate();
        }
      });
    }
    // Typing replaces the letter after d; an empty box means x.
    const edtLetter = g_mapFields.variable;
    edtLetter.addEventListener("focusin", () => {
      // MathLive places the cursor after this event, so the selection waits for it.
      setTimeout(() => edtLetter.executeCommand("selectAll"), 0);
    });
    edtLetter.addEventListener("focusout", () => {
      if (edtLetter.getValue("ascii-math").trim()) return;
      SetFieldText(edtLetter, "x");
      FollowLetters();
      CheckStale();
    });
  }

  let previewTimer;
  let previewId = 0;

  function UpdateOptions() {
    const method = g_ctl.cboMethod.value || AUTO;
    const fixed = g_app.pInfo?.fixed.includes(method);
    $("symbolic-options").hidden = method !== AUTO;
    $("step-options").hidden = !fixed;
    $("delta").disabled = !fixed;
    $("compare").textContent = method === AUTO ? "Compare Engines" : "Compare Methods";
    $("method-info").hidden = method === AUTO;
    $("method-info").textContent = (g_app.pInfo?.descriptions[method] || []).join(" · ");
    $("preview").hidden = true;
    clearTimeout(previewTimer);
    const id = ++previewId;
    if (!fixed || g_app.bBusy) return;
    previewTimer = setTimeout(async () => {
      if (!pool.active?.isReady || g_app.bBusy) return;
      try {
        const text = await pool.active.call("preview", {request: ReadRequest()});
        if (id === previewId) {
          $("preview").textContent = text;
          $("preview").hidden = !text;
        }
      } catch {
        // A cancelled calculation can replace the worker during preview.
      }
    }, 250);
  }

  function ResetOptions() {
    $("engine").value = "auto";
    $("delta").value = "";
    UpdateOptions();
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
    studio.backup();
    for (const id of FIELD_IDS) {
      SetFieldText(g_mapFields[id], row[id] || (id === "variable" ? "x" : ""), "ascii-math");
    }
    FollowLetters();
    CheckStale();
    const method = row.method || AUTO;
    g_ctl.cboMethod.value = method;
    ResetOptions();
    if (method !== AUTO) ShowOptions(true);
  }

  function OnReady(info) {
    $("retry-integral").hidden = true;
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
    $("compare").disabled = g_app.bBusy;
    UpdateOptions();
    g_app.aExamples = info.examples;
    FillCombo(g_ctl.cboExamples, [
      ["", "Examples…"],
      ...info.examples.map((row, index) => [String(index), row.label]),
    ]);
    g_ctl.cboExamples.disabled = false;
    if (!g_app.bBusy) {
      SetStatus(STATUS.ready);
      ClearOutput();
      FollowLetters();
    }
  }

  // ---- updates ------------------------------------------------------------

  // Keeps the four fields (as MathLive values) and the method for the reload.
  function SaveInputs() {
    const method = g_app.pInfo ? g_ctl.cboMethod.value : g_app.szSavedMethod;
    const saved = {method: method || AUTO, engine: $("engine").value, delta: $("delta").value, fields: {}, shown: true};
    for (const id of FIELD_IDS) saved.fields[id] = g_mapFields[id].getValue();
    try {
      sessionStorage.setItem(UPDATE_KEY, JSON.stringify(saved));
    } catch (error) {
      // Storage may be unavailable (a private window, say); the reload still happens.
    }
  }

  // What a saved calculation has for a field. `shown` says that it means what it shows,
  // which is so since 2.0.0.
  function SavedField({fields, shown}, id) {
    const latex = String(fields[id] || (id === "variable" ? "x" : ""));
    return shown ? latex : FieldText.repair(latex);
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
      SetFieldText(g_mapFields[id], SavedField(saved, id));
    }
    g_app.szSavedMethod = saved.method || AUTO;
    if (["auto", "sympy", "rubi", "fricas", "giac"].includes(saved.engine)) $("engine").value = saved.engine;
    $("delta").value = saved.delta || "";
    if ($("engine").value !== "auto") ShowOptions(true);
  }

  $("retry-integral").onclick = () => {
    $("retry-integral").hidden = true;
    ClearError();
    SetStatus(STATUS.python);
    pool.whenReady().then((worker) => OnReady(worker.info), OnFailed);
  };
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
  $("compare").addEventListener("click", () => StartCalculation(true));
  g_ctl.cboMethod.addEventListener("change", () => { UpdateOptions(); CheckStale(); });
  $("engine").addEventListener("change", CheckStale);
  $("delta").addEventListener("input", () => { UpdateOptions(); CheckStale(); });
  for (const id of FIELD_IDS) {
    g_mapFields[id].addEventListener("input", () => {
      plotView.endPreview();
      UpdateOptions();
      CheckStale();
      FollowLetters();
    });
  }
  InitToolbar();
  const pool = new WorkerPool(OnProgress);
  function startIntegral() {
    if (pool.active) return;
    pool.whenReady().then((worker) => OnReady(worker.info), OnFailed);
  }
  studio.connect({
    startIntegral,
    fields: g_mapFields,
    read: ReadRequest,
    signature: InputsText,
    busy: () => g_app.bBusy,
    shareMemory: () => pool.shareMemory(),
    idle: () => g_app.fnOnIdle(),
    calculate: OnCalculate,
    async prepare() {
      const worker = await pool.whenReady();
      return worker.call("start", {request: {...ReadRequest(), method: AUTO}});
    },
    apply(saved) {
      const {method, engine, delta} = saved;
      StopAll();
      for (const id of FIELD_IDS) SetFieldText(g_mapFields[id], SavedField(saved, id));
      if (g_app.pInfo) g_ctl.cboMethod.value = method || AUTO;
      else g_app.szSavedMethod = method || AUTO;
      $("engine").value = engine || "auto";
      $("delta").value = delta || "";
      if (method && method !== AUTO || engine && engine !== "auto") ShowOptions(true);
      ClearError();
      HideGraph();
      ClearOutput();
      $("comparison").hidden = true;
      g_ctl.lblDetail.textContent = "";
      UpdateOptions();
      FollowLetters();
    },
  });
  RestoreInputs();
  SetBusy(false);
  SetStatus(STATUS.python);

  // Follows a promotion, in case Calculate was cancelled while the first worker loaded.
  if (new URLSearchParams(location.search).get("mode") !== "canvas") startIntegral();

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
      if (!updated || reloaded || g_app.bBusy || studio.canvasBusy()) return;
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
      if (data && data.version) g_ctl.lblVersion.textContent = `Integral Studio v${data.version}`;
    })
    .catch(() => {});
})();
