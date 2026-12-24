// Keeps the sheet and the view in this browser. Nothing is sent anywhere.
const KEY = "integral-studio:canvas";
// Integral Studio keeps the data in a file of its own and gives the page this.
export const browserStorage = () => window.studioStorage ?? window.localStorage;
const VERSION = 1;
const WAIT_MS = 400;

// What was saved, or null when there is nothing that can be read.
export function load(storage = browserStorage) {
  try {
    const saved = JSON.parse(storage().getItem(KEY));
    return saved?.version === VERSION ? saved : null;
  } catch {
    return null;
  }
}

// Saves shortly after the last change, and at once when the page is left. Without
// a change nothing is written, so an old tab does not replace what a newer one saved.
export class Saver {
  #timer = 0;
  #changed = false;

  // contents() gives what to save; onResult(true or false) says whether it worked.
  constructor(contents, onResult = () => {}, storage = browserStorage) {
    Object.assign(this, {contents, onResult, storage});
  }

  later() {
    this.#changed = true;
    clearTimeout(this.#timer);
    this.#timer = setTimeout(() => this.now(), WAIT_MS);
  }

  now() {
    clearTimeout(this.#timer);
    if (!this.#changed) return;
    this.#changed = false;
    try {
      this.storage().setItem(KEY, JSON.stringify({version: VERSION, ...this.contents()}));
      this.onResult(true);
    } catch {
      this.onResult(false);
    }
  }
}
