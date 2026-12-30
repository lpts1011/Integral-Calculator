// The three columns: lines, graph and steps. Two dividers set the width of the first
// and the last in percent, and the steps can be folded away to a strip.
const COLUMNS = {
  bar: {divider: "split-bar", start: 27, low: 18, high: 50, side: 1},
  steps: {divider: "split-steps", start: 34, low: 20, high: 55, side: -1},
};
// What the graph always keeps.
const LEAST_GRAPH = 20;
const KEY_STEP = 2;

export class Layout {
  #width = {};
  #closed = false;

  // saved: {bar, steps, closed} from an earlier visit; onChange() after any change.
  constructor(root, button, saved, onChange) {
    Object.assign(this, {root, button, onChange});
    for (const [name, {start}] of Object.entries(COLUMNS)) this.#width[name] = start;
    for (const [name, column] of Object.entries(COLUMNS)) {
      if (Number.isFinite(saved?.[name])) this.#set(name, saved[name]);
      this.#follow(name, column);
    }
    this.#closed = saved?.closed === true;
    this.#show();
    button.addEventListener("click", () => this.toggle());
    // The whole strip opens the steps again.
    button.parentElement.addEventListener("click", (event) => {
      if (this.#closed && event.target !== button) this.toggle();
    });
  }

  toggle() {
    this.#closed = !this.#closed;
    this.#show();
    this.onChange();
  }

  toJSON() {
    return {...this.#width, closed: this.#closed};
  }

  #set(name, wanted) {
    const {low, high} = COLUMNS[name];
    const other = this.#width[name === "bar" ? "steps" : "bar"];
    this.#width[name] = Math.min(high, 100 - LEAST_GRAPH - other, Math.max(low, wanted));
  }

  #show() {
    for (const [name, {divider}] of Object.entries(COLUMNS)) {
      this.root.style.setProperty(`--${name}`, `${this.#width[name]}%`);
      document.getElementById(divider).setAttribute("aria-valuenow", String(Math.round(this.#width[name])));
    }
    this.root.classList.toggle("steps-closed", this.#closed);
    const text = this.#closed ? "Show the steps" : "Hide the steps";
    this.button.textContent = this.#closed ? "◂" : "▸";
    this.button.title = text;
    this.button.setAttribute("aria-label", text);
    this.button.setAttribute("aria-expanded", String(!this.#closed));
  }

  #follow(name, {divider: id, start, low, high, side}) {
    const divider = document.getElementById(id);
    divider.setAttribute("aria-valuemin", String(low));
    divider.setAttribute("aria-valuemax", String(high));
    const move = (wanted) => {
      this.#set(name, wanted);
      this.#show();
      this.onChange();
    };
    divider.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      divider.setPointerCapture(event.pointerId);
      divider.classList.add("dragging");
    });
    divider.addEventListener("pointermove", (event) => {
      if (!divider.hasPointerCapture(event.pointerId)) return;
      const {left, right, width} = this.root.getBoundingClientRect();
      move((100 * (side > 0 ? event.clientX - left : right - event.clientX)) / width);
    });
    divider.addEventListener("lostpointercapture", () => divider.classList.remove("dragging"));
    divider.addEventListener("dblclick", () => move(start));
    divider.addEventListener("keydown", (event) => {
      const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
      if (!step) return;
      event.preventDefault();
      move(this.#width[name] + step * side * KEY_STEP);
    });
  }
}
