// The way an integral is solved: Auto or one of the numerical methods, and the
// two comparisons. It stands above the steps of the selected integral.
export const AUTO = "Auto";

export class MethodBar {
  // null until the engine has said what it offers.
  #info = null;

  // onMethod(method, delta) when one is chosen; onCompare("methods" or "engines").
  constructor(element, {onMethod, onCompare}) {
    this.element = element;
    const part = (name) => element.querySelector(`[data-part="${name}"]`);
    [this.select, this.delta, this.step] = [part("method"), part("delta"), part("step")];
    this.compareMethods = part("methods");
    const change = () => onMethod(this.select.value, this.delta.value.trim());
    this.select.addEventListener("change", change);
    this.delta.addEventListener("change", change);
    this.compareMethods.addEventListener("click", () => onCompare("methods"));
    part("engines").addEventListener("click", () => onCompare("engines"));
  }

  // What the engine offers: {names, fixed, descriptions}.
  offer(info) {
    this.#info = info;
    this.select.replaceChildren(...info.names.map((name) => {
      const text = name === AUTO ? "Auto (exact when possible)" : name;
      return new Option(text, name);
    }));
  }

  // Until the engine is there a saved method is taken as it is.
  knows(method) {
    return Boolean(method) && (this.#info?.names.includes(method) ?? true);
  }

  describe(method) {
    return this.#info?.descriptions[method] ?? [];
  }

  // `line` is null when no integral is selected. The numerical methods need two
  // finite limits.
  show(line, finite) {
    this.element.hidden = !line;
    if (!line) return;
    const method = finite && this.knows(line.method) ? line.method : AUTO;
    if (!this.#info) this.select.replaceChildren(new Option(method, method));
    this.select.value = method;
    this.compareMethods.disabled = !finite;
    this.select.disabled = !finite || !this.#info;
    this.select.title = this.compareMethods.title = finite ? ""
      : "The numerical methods need two finite limits.";
    this.step.hidden = !this.#info?.fixed.includes(method);
    if (document.activeElement !== this.delta) this.delta.value = line.delta ?? "";
  }
}
