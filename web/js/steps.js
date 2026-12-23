// The steps panel: a message, or worked steps.
import {formula} from "./formula.js";

function element(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text) item.textContent = text;
  return item;
}

export class StepsPanel {
  constructor(panel) {
    this.panel = panel;
  }

  showEmpty(text) {
    if (this.panel.textContent === text) return;
    this.panel.replaceChildren(element("p", "steps-empty", text));
  }

  // steps: [{title, why?, latex}]
  show({title, steps}) {
    const heading = element("h2", "steps-title");
    heading.append(formula(title));
    const list = element("ol", "steps-list");
    for (const step of steps) {
      const item = element("li", "step");
      item.append(element("h3", "", step.title));
      if (step.why) item.append(element("p", "", step.why));
      const working = element("div", "formula");
      working.append(formula(step.latex));
      item.append(working);
      list.append(item);
    }
    this.panel.replaceChildren(heading, list);
    this.panel.scrollTop = 0;
  }
}
