// The steps panel: a message, or the worked steps of one integral.
import {copyTexts, titleLatex} from "./answers.js";
import {drawFormulas, formula, formulas} from "./formula.js";

function element(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text) item.textContent = text;
  return item;
}

const seconds = (value) => (value < 1 ? `${Math.max(1, Math.round(value * 1000))} ms` : `${value.toFixed(2)} s`);

export class StepsPanel {
  // The way of solving chosen for each integral, by its LaTeX.
  #chosen = new Map();
  #shown = "";
  // What the panel was last made from. The same is not drawn again.
  #made = [];
  // Shows the same once more, after another way of solving was chosen.
  #again = () => {};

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
    if (this.#isMade(["empty", text])) return;
    this.panel.replaceChildren(element("p", "steps-empty", text));
  }

  #isMade(from) {
    const same = from.length === this.#made.length && from.every((item, i) => item === this.#made[i]);
    this.#made = from;
    return same;
  }

  // Called when the comparison on show is closed.
  onClose = () => {};
  // Called with the text to copy.
  onCopy = () => {};

  // latex: the line; state and comparison: from the solver; labels: the engine's
  // texts; about: what is worth knowing about the chosen method.
  show(latex, state, labels, {comparison = null, about = []} = {}) {
    this.panel.classList.remove("stale");
    this.#again = () => this.show(latex, state, labels, {comparison, about});
    const chosen = this.#chosen.get(latex);
    if (this.#isMade([latex, state, labels, comparison, chosen, JSON.stringify(about)])) return;
    const parts = [];
    const heading = element("h3", "steps-title");
    heading.append(formula(titleLatex(latex, state)));
    parts.push(heading, ...this.#copies(copyTexts(state)));
    if (comparison) parts.push(this.#comparison(comparison));
    if (state?.status === "done") {
      parts.push(...this.#analysis(state.result.model.analysis || []));
      if (state.method) parts.push(...this.#numerical(state, about));
      else parts.push(...this.#methods(latex, state, labels));
      parts.push(element("p", "analysis", `Total time: ${seconds(state.seconds)}`));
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
    drawFormulas(this.panel);
    this.panel.scrollTop = top;
  }

  // A button for each form of the answer.
  #copies(texts) {
    const names = {answer: "Answer", latex: "LaTeX", number: "Number"};
    const about = {
      answer: "Copy the answer as plain text",
      latex: "Copy the answer as LaTeX",
      number: "Copy the answer as a number"};
    const buttons = Object.entries(texts).map(([kind, text]) => {
      const button = element("button", "button", names[kind]);
      button.type = "button";
      button.title = about[kind];
      button.setAttribute("aria-label", about[kind]);
      button.addEventListener("click", () => this.onCopy(text));
      return button;
    });
    if (!buttons.length) return [];
    const row = element("div", "methods copies");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", "Copy");
    row.append(element("span", "", "Copy:"), ...buttons);
    return [row];
  }

  #analysis(lines) {
    return lines.map((line) => {
      const row = element("p", "analysis", line.text);
      if (line.class === "ok" || line.class === "warning") row.classList.add(line.class);
      return row;
    });
  }

  #numerical({method, result}, about) {
    const list = element("dl", "about");
    const add = (name, text) => {
      if (text) list.append(element("dt", "", name), element("dd", "", text));
    };
    add("Method", method);
    add("Formula", about[0]);
    add("Accuracy", about[1]);
    add("Run", result.model.result.detail?.split("; ").slice(1).join("; ").replaceAll("_", " "));
    add("Graph", result.shapes?.note);
    return [list, element("p", "steps-empty",
      "A numerical method has no symbolic steps. Choose Auto for the exact form.")];
  }

  #comparison({status, kind, table, error}) {
    const box = element("section", "comparison");
    const title = element("div", "titlebar");
    title.append(element("h3", "", table?.title
      || (kind === "engines" ? "Engine comparison" : "Numerical comparison")));
    const close = element("button", "button caption", "×");
    close.type = "button";
    close.setAttribute("aria-label", "Close the comparison");
    close.addEventListener("click", () => this.onClose());
    title.append(close);
    box.append(title);
    if (status === "failed") box.append(element("p", "analysis warning", error));
    else if (!table) box.append(element("p", "steps-empty", "Comparing..."));
    else {
      box.append(element("p", "analysis", table.summary));
      const grid = element("table");
      const row = (tag, cells) => {
        const line = element("tr");
        line.append(...cells.map((text) => element(tag, "", text)));
        return line;
      };
      // The answers of the engines can be long, so they come last.
      const order = ([name, answer, ...rest]) =>
        (kind === "engines" ? [name, ...rest, answer] : [name, answer, ...rest]);
      grid.append(row("th", order(table.columns)),
        ...table.rows.map((cells) => row("td", order(cells))));
      const frame = element("div", "table");
      frame.append(grid);
      box.append(frame);
    }
    return box;
  }

  #methods(latex, state, labels) {
    const {methods} = state;
    if (!methods.length) return [element("p", "steps-empty", labels.steps_unavailable)];
    const found = methods.findIndex((method) => method.label === this.#chosen.get(latex));
    const chosen = Math.max(0, found);
    const list = element("ol", "steps-list");
    list.append(...methods[chosen].steps.map((step) => this.#step(step, labels)));
    if (methods.length < 2) return [list];
    const picker = element("div", "methods picker");
    picker.setAttribute("role", "group");
    picker.setAttribute("aria-label", "Methods");
    picker.append(element("span", "", "Methods:"));
    methods.forEach((method, index) => {
      const button = element("button", "button", `${index + 1}. ${method.label}`);
      button.type = "button";
      button.setAttribute("aria-pressed", String(index === chosen));
      button.addEventListener("click", () => {
        this.#chosen.set(latex, method.label);
        this.#again();
        this.panel.querySelectorAll(".picker button")[index].focus();
      });
      picker.append(button);
    });
    return [picker, list];
  }

  #step(step, labels) {
    const item = element("li", "step");
    item.append(element("h4", "", labels[step.key] || step.key));
    const working = element("div", "formula");
    if (step.latex) working.append(...formulas(step.latex));
    else working.textContent = step.text || "";
    item.append(working);
    if (step.why) item.append(element("p", "", step.why));
    if (step.detail_key) item.append(element("p", "", labels[step.detail_key] || ""));
    return item;
  }
}
