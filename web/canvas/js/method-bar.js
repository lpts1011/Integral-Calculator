// The way an integral is solved: Auto, one engine or one of the numerical methods,
// and the two comparisons. It stands above the steps of the selected integral.
export const AUTO = "Auto";

export class MethodBar {
  // null until the engine has said what it offers.
  #info = null;
  #engines = null;

  // onMethod({method, delta, engine}) after a choice; onCompare("methods" or "engines").
  constructor(element, {onMethod, onCompare}) {
    this.element = element;
    const part = (name) => element.querySelector(`[data-part="${name}"]`);
    [this.select, this.delta, this.step] = [part("method"), part("delta"), part("step")];
    [this.engine, this.symbolic] = [part("engine"), part("symbolic")];
    this.compareMethods = part("methods");
    const change = () => onMethod({
      method: this.select.value, delta: this.delta.value.trim(), engine: this.engine.value});
    this.engine.addEventListener("change", change);
    this.select.addEventListener("change", change);
    this.delta.addEventListener("change", change);
    this.compareMethods.addEventListener("click", () => onCompare("methods"));
    this.compareEngines = part("engines");
    this.compareEngines.addEventListener("click", () => onCompare("engines"));
  }

  // What the engine offers: {names, fixed, descriptions}.
  offer(info) {
    this.#info = info;
    this.select.replaceChildren(...info.names.map((name) => {
      const text = name === AUTO ? "Auto (exact when possible)" : name;
      return new Option(text, name);
    }));
  }

  // The engines on this computer or in the browser: [{id, name}].
  offerEngines(engines) {
    this.#engines = engines;
    this.engine.replaceChildren(new Option("Auto (all, checked)", ""),
      ...engines.map(({id, name}) => new Option(name, id)));
  }

  has(engine) {
    return Boolean(engine) && (this.#engines?.some(({id}) => id === engine) ?? true);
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
    const needs = "The numerical methods need two finite limits.";
    this.select.title = finite ? "" : needs;
    this.compareMethods.title = finite ? "Compare the methods" : needs;
    this.symbolic.hidden = this.compareEngines.hidden = method !== AUTO;
    const engine = this.has(line.engine) ? line.engine : "";
    if (!this.#engines) this.engine.replaceChildren(new Option(engine || "Auto", engine));
    this.engine.value = engine;
    this.engine.disabled = !this.#engines;
    this.step.hidden = !this.#info?.fixed.includes(method);
    if (document.activeElement !== this.delta) this.delta.value = line.delta ?? "";
  }
}
