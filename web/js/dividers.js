// The two dividers. Each sets one size, in percent, as a CSS variable.
const DIVIDERS = [
  {id: "split-bar", name: "--bar", start: 30, low: 18, high: 60, axis: "x"},
  {id: "split-graph", name: "--graph", start: 60, low: 20, high: 85, axis: "y"},
];
const KEY_STEP = 2;

export function initDividers(root) {
  for (const {id, name, start, low, high, axis} of DIVIDERS) {
    const divider = document.getElementById(id);
    let value = start;

    const set = (wanted) => {
      value = Math.min(high, Math.max(low, wanted));
      root.style.setProperty(name, `${value}%`);
      divider.setAttribute("aria-valuenow", String(Math.round(value)));
    };
    divider.setAttribute("aria-valuemin", String(low));
    divider.setAttribute("aria-valuemax", String(high));
    set(start);

    divider.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      divider.setPointerCapture(event.pointerId);
      divider.classList.add("dragging");
    });
    divider.addEventListener("pointermove", (event) => {
      if (!divider.hasPointerCapture(event.pointerId)) return;
      const box = root.getBoundingClientRect();
      set(axis === "x"
        ? (100 * (event.clientX - box.left)) / box.width
        : (100 * (event.clientY - box.top)) / box.height);
    });
    divider.addEventListener("lostpointercapture", () => divider.classList.remove("dragging"));
    divider.addEventListener("dblclick", () => set(start));
    divider.addEventListener("keydown", (event) => {
      const step = {ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1}[event.key];
      if (!step) return;
      event.preventDefault();
      set(value + step * KEY_STEP);
    });
  }
}
