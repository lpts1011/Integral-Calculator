// Solves the integrals of the sheet, one at a time, the selected line first.
// Answers are kept by what was asked, so the same integral is never solved twice.
import {desktopState} from "./desktop-port.js";
import {StoppedError, WorkerPool} from "./worker-pool.js";

const EXACT_MS = 20_000;
const FALLBACK_MS = 8_000;
const RECOGNISE_MS = 6_000;
const METHODS_MS = 3_000;
const COMPARE_MS = 40_000;
const FRICAS_MS = 15_000;
// Python itself stops after two seconds, unless a single point takes too long.
const POINTS_MS = 6_000;
const POINTS = "points";
// The "≈" value is shown when the exact form takes longer than this.
const ESTIMATE_AFTER_MS = 500;
// A request must stand this long, so that typing does not start one per key.
const SETTLE_MS = 350;
// How long an integral that nobody wants any more may still run.
const GRACE_MS = 600;
const MOST_KEPT = 200;
const BROWSER_ENGINES = [
  {id: "sympy", name: "SymPy"}, {id: "rubi", name: "Rubi rules"}, {id: "fricas", name: "FriCAS"},
  {id: "giac", name: "Giac"}];
const TIMED_OUT = Symbol("timed out");

const keyOf = (request) => JSON.stringify(request);

// Comparing the methods does not depend on the chosen one, only on the step size.
const compared = (kind, {method, delta, engine, ...integral}) =>
  (kind === "methods" && delta ? {...integral, delta} : integral);

// Time spent calculating. It stands still while packages load or a worker starts.
class Clock {
  constructor() {
    this.total = 0;
    this.since = null;
    this.listeners = new Set();
  }

  run(on) {
    if (on === (this.since !== null)) return;
    if (on) this.since = performance.now();
    else {
      this.total += performance.now() - this.since;
      this.since = null;
    }
    this.listeners.forEach((listener) => listener());
  }

  get seconds() {
    return (this.total + (this.since === null ? 0 : performance.now() - this.since)) / 1000;
  }

  // Resolves to TIMED_OUT when the promise takes more than `limit` ms of this clock.
  limit(promise, limit) {
    const end = this.seconds * 1000 + limit;
    return new Promise((resolve, reject) => {
      let timer = 0;
      const plan = () => {
        clearTimeout(timer);
        if (this.since === null) return;
        timer = setTimeout(() => finish(resolve)(TIMED_OUT), end - this.seconds * 1000);
      };
      const finish = (settle) => (value) => {
        clearTimeout(timer);
        this.listeners.delete(plan);
        settle(value);
      };
      this.listeners.add(plan);
      plan();
      promise.then(finish(resolve), finish(reject));
    });
  }
}

// What is known about one request:
// {status: "waiting" | "solving" | "done" | "failed" | "cancelled",
//  estimate?, result?, methods?, error?, seconds?}
export class Solver {
  #known = new Map();
  // The comparison asked for on each line, "methods" or "engines", and what is known:
  // {status: "waiting" | "running" | "done" | "failed", kind, table?, error?}.
  #asked = new Map();
  #comparisons = new Map();
  #wanted = new Map();
  // The points whose exact coordinates are wanted: {args, answer}. Only the newest count.
  #points = null;
  #selected = null;
  // {key}: a new object for each run, so that a stopped run is never taken for a later one.
  #running = null;
  #grace = 0;
  #settle = 0;
  #pool = null;
  // Definite answers that FriCAS has still to check: key -> {context, shown}.
  #checks = new Map();

  // onUpdate(ids) after any change; onBusy(true or false); onLabels(labels, methods) once.
  // exactMs is the time limit for the exact form; tests lower it.
  constructor({onUpdate, onBusy, onLabels, onEngine = () => {}, exactMs = EXACT_MS}) {
    Object.assign(this, {onUpdate, onBusy, onLabels, onEngine, exactMs});
  }

  // Starts Python. Before this, requests only wait.
  // `ready` resolves when Python in the browser may start as well; the engine on
  // this computer does not wait for that. onEngine({desktop, reason, engines}).
  async begin(ready) {
    const {available, reason} = await desktopState();
    if (!available) await ready;
    this.#pool = new WorkerPool(available);
    this.#pool.whenReady().then((worker) => worker.ready).then(({labels, methods, engines}) => {
      this.onEngine({desktop: this.#pool.desktop, reason, engines: engines ?? BROWSER_ENGINES});
      this.onLabels(labels, methods);
    }, () => {});
    this.#next();
  }

  // The integrals on the sheet now: [{id, request}].
  want(integrals, selected) {
    const now = performance.now();
    const before = this.#wanted;
    this.#wanted = new Map(integrals.map(({id, request}) => {
      const key = keyOf(request);
      const old = before.get(id);
      return [id, old?.key === key ? old : {key, request, since: now}];
    }));
    this.#selected = selected;
    for (const {key} of this.#wanted.values()) {
      if (!this.#known.has(key)) this.#known.set(key, {status: "waiting"});
    }
    this.#forget();
    this.#dropUnwanted();
    this.#next();
  }

  // Whether a second Python is waiting to take over.
  get hasSpare() {
    return Boolean(this.#pool?.spare?.isReady);
  }

  select(id) {
    this.#selected = id;
  }

  state(id) {
    return this.#known.get(this.#wanted.get(id)?.key) || null;
  }

  cancel(id) {
    const wanted = this.#wanted.get(id);
    if (!wanted) return;
    this.#set(wanted.key, {status: "cancelled"});
    if (this.#running?.key === wanted.key) this.#stop();
  }

  retry(id) {
    const wanted = this.#wanted.get(id);
    if (!wanted) return;
    this.#set(wanted.key, {status: "waiting"});
    this.#next();
  }

  compare(id, kind) {
    if (!this.#wanted.has(id)) return;
    this.#asked.set(id, kind);
    const key = this.#comparisonKey(id);
    const old = this.#comparisons.get(key);
    if (!old || old.status === "failed") this.#comparisons.set(key, {status: "waiting", kind});
    this.onUpdate([id]);
    this.#next();
  }

  comparison(id) {
    return this.#comparisons.get(this.#comparisonKey(id)) || null;
  }

  closeComparison(id) {
    const key = this.#comparisonKey(id);
    this.#asked.delete(id);
    if (key && !this.#isWanted(key) && this.#comparisons.get(key)?.status !== "done") {
      this.#comparisons.delete(key);
      if (this.#running?.key === key) this.#stop();
    }
    this.onUpdate([id]);
  }

  // Exact coordinates of special points (python/exact_points.py), when nothing else is
  // to be done. Resolves to null when others are asked about before it was their turn.
  exactPoints(...args) {
    this.#points?.answer(null);
    return new Promise((answer) => {
      this.#points = {args, answer};
      this.#next();
    });
  }

  #comparisonKey(id) {
    const [kind, wanted] = [this.#asked.get(id), this.#wanted.get(id)];
    return kind && wanted ? `${kind}:${keyOf(compared(kind, wanted.request))}` : null;
  }

  #isWanted(key) {
    return key === POINTS || [...this.#wanted].some(([id, item]) =>
      item.key === key || this.#comparisonKey(id) === key);
  }

  // The oldest answers go first.
  #forget() {
    for (const key of this.#known.keys()) {
      if (this.#known.size <= MOST_KEPT) return;
      if (!this.#isWanted(key)) this.#known.delete(key);
    }
  }

  #set(key, state) {
    this.#known.set(key, state);
    this.onUpdate([...this.#wanted].filter(([, item]) => item.key === key).map(([id]) => id));
  }

  #stop() {
    clearTimeout(this.#grace);
    this.#grace = 0;
    this.#running = null;
    this.#pool.promote();
    this.#next();
  }

  #dropUnwanted() {
    const unwanted = this.#running && !this.#isWanted(this.#running.key);
    if (!unwanted) {
      clearTimeout(this.#grace);
      this.#grace = 0;
    } else if (!this.#grace) {
      const run = this.#running;
      this.#grace = setTimeout(() => {
        this.#grace = 0;
        if (this.#running !== run || this.#isWanted(run.key)) return;
        this.#known.delete(run.key);
        this.#comparisons.delete(run.key);
        this.#stop();
      }, GRACE_MS);
    }
  }

  #next() {
    clearTimeout(this.#settle);
    if (this.#running || !this.#pool) return;
    const waiting = [...this.#wanted]
      .filter(([, {key}]) => this.#known.get(key)?.status === "waiting")
      .sort(([a], [b]) => (b === this.#selected) - (a === this.#selected));
    const now = performance.now();
    const due = waiting.find(([, {since}]) => now - since >= SETTLE_MS);
    if (due) {
      const {key, request} = due[1];
      this.#set(key, {status: "solving"});
      this.#run(key, (live) => this.#work(key, request, live),
        (error) => this.#set(key, {status: "failed", error}));
      return;
    }
    if (waiting.length) this.#settle = setTimeout(() => this.#next(), SETTLE_MS / 2);
    else if (this.#compareNext() || this.#checkNext()) return;
    this.onBusy(false);
    if (!waiting.length) this.#pointsNext();
  }

  // Whether there was a comparison to begin.
  #compareNext() {
    for (const [id, {request}] of this.#wanted) {
      const key = this.#comparisonKey(id);
      const {status, kind} = this.#comparisons.get(key) || {};
      if (status !== "waiting") continue;
      const set = (state) => {
        this.#comparisons.set(key, {kind, ...state});
        this.onUpdate([...this.#wanted.keys()].filter((line) => this.#comparisonKey(line) === key));
      };
      set({status: "running"});
      this.#run(key, (live) => this.#tabulate(kind, compared(kind, request), live, set),
        (error) => set({status: "failed", error}));
      return true;
    }
    return false;
  }

  // Whether there was an answer to check. Loading FriCAS is no part of the queue, so that
  // other lines are solved meanwhile.
  #checkNext() {
    for (const [key, {context, shown}] of this.#checks) {
      const state = this.#known.get(key);
      if (state?.status !== "done" || !this.#isWanted(key)) {
        this.#checks.delete(key);
        // It is checked when it is wanted again.
        if (state?.fricas?.state === "checking") this.#known.delete(key);
        continue;
      }
      const worker = this.#pool.active;
      if (!worker.hasFricas && !this.#pool.desktop) {
        worker.loadingFricas ||= worker.call("load_fricas").then(() => {
          worker.hasFricas = true;
          this.#next();
        }).catch(() => {});
        return false;
      }
      this.#checks.delete(key);
      const say = (fricas) => this.#set(key, {...this.#known.get(key), fricas});
      this.#run(key, async (live) => {
        const clock = new Clock();
        const port = await this.#worker(clock, live);
        const said = await clock.limit(port.call("check_with_fricas", context, shown), FRICAS_MS);
        if (!live()) return;
        if (said === TIMED_OUT) this.#pool.promote();
        // Another worker took over, and it has no FriCAS yet.
        if (said?.needs) this.#checks.set(key, {context, shown});
        else say(said === TIMED_OUT ? {state: "timeout"} : said);
      }, () => say(null), false);
      return true;
    }
    return false;
  }

  #pointsNext() {
    if (!this.#points) return;
    const {args, answer} = this.#points;
    this.#points = null;
    const none = () => answer(args[2].map(() => null));
    this.#run(POINTS, async (live) => {
      const clock = new Clock();
      const worker = await this.#worker(clock, live);
      const found = await clock.limit(worker.call("exact_points", ...args), POINTS_MS);
      if (!live()) return;
      if (found === TIMED_OUT) {
        this.#pool.promote();
        none();
      } else answer(found);
    }, none);
  }

  async #run(key, work, fail, busy = key !== POINTS) {
    const run = {key};
    this.#running = run;
    this.onBusy(busy);
    const live = () => this.#running === run;
    try {
      await work(live);
    } catch (error) {
      if (live() && !(error instanceof StoppedError)) {
        // solve_api catches Python's errors, so the worker itself is in trouble.
        fail(error.message);
        this.#pool.promote();
      }
    }
    if (!live()) return;
    this.#running = null;
    this.#next();
  }

  // A ready worker, with a clock that stands still while something loads.
  async #worker(clock, live) {
    clock.run(false);
    const worker = await this.#pool.whenReady();
    if (!live()) throw new StoppedError();
    worker.onLoading = (on) => clock.run(!on);
    clock.run(true);
    return worker;
  }

  async #tabulate(kind, request, live, set) {
    const clock = new Clock();
    const worker = await this.#worker(clock, live);
    // Any method makes the engine check the limits; a step size needs a fixed rule.
    const method = request.delta ? "Simpson" : "Adaptive Gauss-Kronrod";
    const started = await worker.call("start", kind === "methods" ? {...request, method} : request);
    const table = started.error ? started
      : await clock.limit(worker.call("compare", started.context, started.path), COMPARE_MS);
    if (!live()) return;
    if (table === TIMED_OUT) {
      this.#pool.promote();
      set({status: "failed", error: "The comparison took too long."});
    } else if (table.error) set({status: "failed", error: table.error});
    else set({status: "done", table});
  }

  // The order and the limits are those of Integral-Calculator-Web.
  async #work(key, request, live) {
    const clock = new Clock();
    const ready = () => this.#worker(clock, live);
    const again = () => {
      this.#pool.promote();
      return ready();
    };
    const checked = (value) => {
      if (!live()) throw new StoppedError();
      return value;
    };
    const fail = (error) => this.#set(key, {status: "failed", error});

    let worker = await ready();
    const started = checked(await worker.call("start", request));
    if (started.error) {
      fail(started.error);
      return;
    }
    const {context, path} = started;
    if (path === "numerical") {
      const found = checked(
        await clock.limit(worker.call("numerical", context, request.method), this.exactMs));
      if (found === TIMED_OUT) this.#pool.promote();
      if (found === TIMED_OUT || found.error) fail(found.error || "This method took too long.");
      else {
        this.#set(key, {
          status: "done", result: found, methods: [], seconds: clock.seconds, method: request.method});
      }
      return;
    }
    // One chosen engine stands for itself: no number from elsewhere, no second try.
    const estimate = request.engine ? {stop() {}}
      : this.#estimateLater(key, context, path, live);
    let result;
    try {
      result = checked(await clock.limit(worker.call("exact", context, path), this.exactMs));
    } finally {
      estimate.stop();
    }
    if (result === TIMED_OUT && request.engine) {
      this.#pool.promote();
      fail("The chosen engine did not finish in time.");
      return;
    }
    if (result === TIMED_OUT) {
      worker = await again();
      result = checked(await clock.limit(worker.call("fallback", context, path, true), FALLBACK_MS));
      if (started.timeout_error && (result === TIMED_OUT || result.error)) {
        // An indefinite integral has no number to fall back on.
        if (result === TIMED_OUT) this.#pool.promote();
        fail(started.timeout_error);
        return;
      }
      if (result === TIMED_OUT) {
        worker = await again();
        result = checked(await worker.call("fallback", context, path, false));
      }
    }
    if (result.candidate) {
      const found = checked(
        await clock.limit(worker.call("recognize", context, result.candidate), RECOGNISE_MS));
      if (found === TIMED_OUT) worker = await again();
      else if (found) {
        Object.assign(result, found);
        if (found.steps?.length) result.methods = [{label: "", steps: found.steps}];
      }
    }
    if (result.error) {
      fail(result.error);
      return;
    }
    const seconds = clock.seconds;
    let done = {status: "done", result, methods: result.methods || [], seconds};
    const checks = Boolean(context.lower) && !request.engine;
    if (checks) {
      // FriCAS works the integral out as well, and the engine compares the two, once no
      // other line waits (#checkNext).
      done.fricas = {state: "checking"};
      this.#checks.set(key, {context, shown: result.shown});
    }
    this.#set(key, done);
    if (!result.can_extend) return;
    // Other ways to solve it have their own time, and may fail without harm.
    try {
      const methods = checked(await clock.limit(worker.call("alternatives"), METHODS_MS));
      if (methods === TIMED_OUT) this.#pool.promote();
      else if (methods.length > done.methods.length) this.#set(key, {...done, methods});
    } catch (error) {
      if (error instanceof StoppedError) throw error;
      console.warn("Other methods are not available:", error);
    }
  }

  // The number, from the idle spare, while the exact form is still being sought.
  #estimateLater(key, context, path, live) {
    let wanted = true;
    let timer = 0;
    const attempt = async () => {
      const {spare} = this.#pool;
      if (!live() || !wanted || !context.lower) return;
      if (!spare?.isReady || spare.pending.size) {
        // Soon after the start the spare is still loading.
        timer = setTimeout(attempt, ESTIMATE_AFTER_MS / 2);
        return;
      }
      spare.estimating = true;
      try {
        const estimate = await spare.call("fallback", context, path, false);
        if (live() && wanted && estimate.model?.result?.latex) {
          this.#set(key, {status: "solving", estimate});
        }
      } catch {
        // The exact form is still on its way.
      } finally {
        spare.estimating = false;
      }
    };
    timer = setTimeout(attempt, ESTIMATE_AFTER_MS);
    return {
      stop() {
        wanted = false;
        clearTimeout(timer);
      },
    };
  }
}
