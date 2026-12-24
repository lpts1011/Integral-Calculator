// Solver workers: the active one and a warm spare. Python cannot be interrupted,
// so a solution that takes too long is stopped with its whole worker, and the
// spare takes over at once. Taken over from Integral Calculator Web's app.js.
//
// A worker is Integral Calculator's own engine when it is there (desktop-port.js),
// and otherwise Python in the browser.
import {DesktopPort} from "./desktop-port.js";

// Small devices keep one worker: several Pythons can get the page killed.
const LEAN = typeof window !== "undefined"
  && (window.parent !== window || window.matchMedia("(pointer: coarse)").matches || (navigator.deviceMemory || 8) <= 4);

export class StoppedError extends Error {}

class SolverWorker {
  constructor(desktop) {
    this.isReady = this.stopped = false;
    this.nextId = 1;
    this.pending = new Map();
    // Called with true and false around the time a call waits for scipy.
    this.onLoading = () => {};
    this.ready = new Promise((resolve, reject) => {
      this.resolveReady = resolve;
      this.rejectReady = reject;
    });
    this.ready.catch(() => {});
    this.worker = desktop ? new DesktopPort()
      : new Worker(new URL("./solver-worker.js", import.meta.url), {type: "module"});
    this.worker.onmessage = ({data}) => this.#receive(data);
    this.worker.onerror = (event) => {
      event.preventDefault();
      this.#fail(new Error(event.message || "The calculator stopped unexpectedly."));
    };
  }

  #receive(message) {
    if (this.stopped) return;
    if (message.type === "ready") {
      this.isReady = true;
      this.resolveReady(message);
    } else if (message.type === "loading") {
      this.onLoading(message.on);
    } else if (message.id === "start") {
      this.#fail(new Error(message.message));
    } else {
      const waiting = this.pending.get(message.id);
      this.pending.delete(message.id);
      if (message.type === "reply") waiting?.resolve(message.value);
      else waiting?.reject(new Error(message.message));
    }
  }

  call(name, ...args) {
    if (this.stopped) return Promise.reject(new StoppedError());
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, {resolve, reject});
      this.worker.postMessage({id, name, args});
    });
  }

  #fail(error) {
    // A failed startup can be the last retry. Release its Python runtime
    // even when no replacement will be requested.
    if (!this.isReady && !this.stopped) {
      this.stopped = true;
      this.worker.terminate();
    }
    this.rejectReady(error);
    for (const waiting of this.pending.values()) waiting.reject(error);
    this.pending.clear();
  }

  stop() {
    if (this.stopped) return;
    this.stopped = true;
    this.worker.terminate();
    this.#fail(new StoppedError());
  }
}

export class WorkerPool {
  constructor(desktop = false) {
    this.desktop = desktop;
    this.spare = null;
    this.active = this.#spawn();
    this.#warm(this.active);
  }

  #spawn() {
    const worker = new SolverWorker(this.desktop);
    worker.ready.catch(() => {
      if (worker !== this.spare) return;
      this.spare = null;
      worker.stop();
    });
    return worker;
  }

  // scipy on the active worker, then a spare: by then its files are cached.
  #warm(worker) {
    worker.ready
      .then(() => worker.call("preload", !LEAN).catch(() => {}))
      .then(() => {
        if (LEAN || worker !== this.active || this.spare) return null;
        const spare = this.#spawn();
        this.spare = spare;
        return spare.ready.then(() => spare.call("preload", true));
      })
      .catch(() => {});
  }

  // Stops the active worker, whatever it is doing.
  promote() {
    this.active.stop();
    if (this.spare?.estimating) {
      this.spare.stop();
      this.spare = null;
    }
    this.active = this.spare || this.#spawn();
    this.spare = null;
    this.#warm(this.active);
  }

  // A worker that fails to start is replaced once before giving up.
  async whenReady() {
    for (let replaced = false; ;) {
      const worker = this.active;
      try {
        await worker.ready;
        if (worker === this.active) return worker;
      } catch (error) {
        if (worker !== this.active) continue;
        if ((replaced && !this.desktop) || error instanceof StoppedError) throw error;
        // The server has been stopped: go on in the browser.
        if (replaced) this.desktop = false;
        replaced = true;
        this.promote();
      }
    }
  }
}
