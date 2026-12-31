// The integrals solved so far, newest first, kept in this browser.
import {browserStorage} from "./store.js";

const KEY = "integral-studio:canvas-history";
const MOST = 100;

export class History {
  constructor(storage = browserStorage) {
    this.storage = storage;
    this.entries = [];
    this.refresh();
  }

  refresh() {
    if (this.memoryOnly) return;
    try {
      const saved = JSON.parse(this.storage().getItem(KEY));
      this.entries = [];
      if (Array.isArray(saved)) {
        this.entries = saved.filter((entry) =>
          typeof entry?.latex === "string" && typeof entry.shown === "string").slice(0, MOST);
      }
    } catch {
      // Nothing that can be read.
    }
  }

  // {latex: to solve it again, shown: with its answer, note, method, delta, engine}.
  // The same integral solved again moves to the top.
  add(entry) {
    const same = ({latex, method, delta, engine, degrees}) => latex === entry.latex && degrees === entry.degrees
      && method === entry.method && delta === entry.delta && engine === entry.engine;
    this.entries = [entry, ...this.entries.filter((old) => !same(old))].slice(0, MOST);
    this.#save();
  }

  restore(entries) {
    for (const entry of this.entries.slice().reverse()) entries = entries.filter(
      (old) => old.latex !== entry.latex || old.degrees !== entry.degrees || old.method !== entry.method
        || old.delta !== entry.delta || old.engine !== entry.engine);
    this.entries = this.entries.concat(entries).slice(0, MOST);
    this.#save();
  }

  clear() {
    this.entries = [];
    this.#save();
  }

  #save() {
    try {
      this.storage().setItem(KEY, JSON.stringify(this.entries));
    } catch {
      this.memoryOnly = true;
    }
  }
}
