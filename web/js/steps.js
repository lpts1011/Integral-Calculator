// The steps panel: a message, or the worked steps of one integral.
import {titleLatex} from "./answers.js";
import {formula} from "./formula.js";

function element(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text) item.textContent = text;
  return item;
}

export class StepsPanel {
  // The way of solving chosen for each integral, by its LaTeX.
  #chosen = new Map();
  #shown = "";

  constructor(panel) {
    this.panel = panel;
  }

  // The steps belong to an integral that is being changed.
  setStale() {
    this.panel.classList.add("stale");
  }

  showEmpty(text) {
    this.panel.classList.remove("stale");
    this.#shown = "";
    this.panel.replaceChildren(element("p", "steps-empty", text));
  }

  // latex: the line; state: from the solver; labels: the engine's texts.
  show(latex, state, labels) {
    this.panel.classList.remove("stale");
    const parts = [];
    const heading = element("h3", "steps-title");
    heading.append(formula(titleLatex(latex, state)));
    parts.push(heading);
    if (state?.status === "done") {
      parts.push(...this.#analysis(state.result.model.analysis || []));
      parts.push(...this.#methods(latex, state, labels));
    } else if (state?.status === "failed") {
      parts.push(element("p", "steps-empty", state.error));
    } else if (state?.status === "cancelled") {
      parts.push(element("p", "steps-empty", "Cancelled."));
    } else {
      parts.push(element("p", "steps-empty", "Calculating..."));
    }
    // More methods may arrive while the reader is halfway down.
    const top = this.#shown === latex ? this.panel.scrollTop : 0;
    this.#shown = latex;
    this.panel.replaceChildren(...parts);
    this.panel.scrollTop = top;
  }

  #analysis(lines) {
    return lines.map((line) => {
      const row = element("p", "analysis", line.text);
      if (line.class === "ok" || line.class === "warning") row.classList.add(line.class);
      return row;
    });
  }

  #methods(latex, state, labels) {
    const {methods} = state;
    if (!methods.length) return [element("p", "steps-empty", labels.steps_unavailable)];
    const found = methods.findIndex((method) => method.label === this.#chosen.get(latex));
    const chosen = Math.max(0, found);
    const list = element("ol", "steps-list");
    list.append(...methods[chosen].steps.map((step) => this.#step(step, labels)));
    if (methods.length < 2) return [list];
    const picker = element("div", "methods");
    picker.setAttribute("role", "group");
    picker.setAttribute("aria-label", "Methods");
    picker.append(element("span", "", "Methods:"));
    methods.forEach((method, index) => {
      const button = element("button", "button", `${index + 1}. ${method.label}`);
      button.type = "button";
      button.setAttribute("aria-pressed", String(index === chosen));
      button.addEventListener("click", () => {
        this.#chosen.set(latex, method.label);
        this.show(latex, state, labels);
        this.panel.querySelectorAll(".methods button")[index].focus();
      });
      picker.append(button);
    });
    return [picker, list];
  }

  #step(step, labels) {
    const item = element("li", "step");
    item.append(element("h4", "", labels[step.key] || step.key));
    const working = element("div", "formula");
    if (step.latex) working.append(formula(step.latex));
    else working.textContent = step.text || "";
    item.append(working);
    if (step.why) item.append(element("p", "", step.why));
    if (step.detail_key) item.append(element("p", "", labels[step.detail_key] || ""));
    return item;
  }
}
