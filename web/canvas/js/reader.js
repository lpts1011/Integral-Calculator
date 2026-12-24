// The page's side of the line reader. Only the newest sheet matters: while one
// is being read, later ones replace each other.
export class Reader {
  #worker = new Worker(new URL("./reader-worker.js", import.meta.url), {type: "module"});
  #waiting = null;
  #busy = false;

  // onStatus(text, state) with state loading, ready or failed; onResults(results).
  constructor({onStatus, onResults}) {
    this.#worker.onmessage = ({data}) => {
      if (data.type === "progress") onStatus(data.text, "loading");
      else if (data.type === "ready") onStatus("Ready", "ready");
      else if (data.type === "failed") onStatus(`The calculator could not load: ${data.message}`, "failed");
      else {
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

  #send() {
    if (this.#busy || !this.#waiting) return;
    this.#busy = true;
    this.#worker.postMessage({id: 0, lines: this.#waiting});
    this.#waiting = null;
  }
}
