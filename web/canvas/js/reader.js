const MOST_KEPT = 500;

// The page's side of the line reader. Only the newest sheet matters: while one
// is being read, later ones replace each other. The exact values of numbers are worked out
// afterwards, one at a time, so that they never hold up what is typed.
export class Reader {
  #worker = new Worker(new URL("./reader-worker.js", import.meta.url), {type: "module"});
  #waiting = null;
  #busy = false;
  // formula -> {latex, value, decimal}, or null when there is nothing to add to the decimal.
  #exact = new Map();
  #open = [];

  // onStatus(text, state) with state loading, ready or failed; onResults(results);
  // onExact() when an exact value is there.
  constructor({onStatus, onResults, onExact = () => {}}) {
    this.#worker.onmessage = ({data}) => {
      if (data.type === "progress") onStatus(data.text, "loading");
      else if (data.type === "ready") onStatus("Ready", "ready");
      else if (data.type === "failed") onStatus(`The calculator could not load: ${data.message}`, "failed");
      else if (data.type === "exact") {
        this.#busy = false;
        if (this.#exact.size >= MOST_KEPT) this.#exact.clear();
        this.#exact.set(data.formula, data.exact);
        if (data.exact) onExact(data.formula);
        this.#send();
      } else {
        this.#busy = false;
        if (data.error) console.error("line reader:", data.error);
        // A newer sheet is on its way, so this one is out of date.
        else if (!this.#waiting) onResults(data.results);
        this.#send();
      }
    };
    this.#worker.onerror = (event) => {
      event.preventDefault();
      onStatus(`The calculator could not load: ${event.message || "the worker stopped"}`, "failed");
    };
  }

  read(lines) {
    this.#waiting = lines;
    this.#send();
  }

  // The numbers on the sheet as it is now.
  want(formulas) {
    this.#open = formulas.filter((formula) => !this.#exact.has(formula));
    this.#send();
  }

  exact(formula) {
    return this.#exact.get(formula) ?? null;
  }

  #send() {
    if (this.#busy) return;
    if (!this.#waiting) {
      const formula = this.#open.shift();
      if (formula === undefined) return;
      this.#busy = true;
      this.#worker.postMessage({formula});
      return;
    }
    this.#busy = true;
    this.#worker.postMessage({id: 0, lines: this.#waiting});
    this.#waiting = null;
  }
}
