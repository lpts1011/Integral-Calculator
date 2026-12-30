// The list of lines: one formula field for each line of the sheet.
import {fieldText} from "./from-text.js";
import {handleTyping, improveTyping, selectFunctionBefore} from "./editing.js";
import {drawFormulas, formula} from "./formula.js";
import {DomainBoxes} from "./domain.js";
import {Slider} from "./slider.js";
import {completeIntegral, completeSlope, focusField, handleTab, insertIntegral, leaveDerivative} from "./integral-entry.js";

// MathLive focuses a field a second time, this long after it got the focus.
const SECOND_FOCUS_MS = 60;
const CROSS = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15"/></svg>';

function button(className, label) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = className;
  if (label) element.setAttribute("aria-label", label);
  return element;
}

// For 60 ms after a focus MathLive refuses to blur a field. If the field is
// removed then, the next focus fails, because it still wants to blur the old one.
// So this ends the wait. These are inner parts of MathLive 0.110.0.
function letGo(field) {
  const inner = field._mathfield;
  if (!inner) return;
  inner.focusBlurInProgress = false;
  inner.onBlur({dispatchEvents: false});
}

export class LineList {
  #rows = new Map();
  // The line that should have the caret; null while Tab chooses one.
  #wanted = null;
  // The lines whose second focus is still to come.
  #unsettled = new Set();

  onAction = () => {};
  // A slider was moved to a number, written as `text`.
  onSlide = () => {};

  constructor(element, sheet) {
    this.element = element;
    this.sheet = sheet;
    this.addButton = button("button", "");
    this.addButton.id = "add-line";
    this.addButton.textContent = "Add a line";
    this.addButton.addEventListener("click", () => {
      const last = sheet.lines.at(-1);
      if (last.latex) sheet.add();
      else this.focus(last.id);
    });
    element.append(this.addButton);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Tab" && event.target.localName !== "math-field") this.#wanted = null;
    }, {capture: true});
    sheet.subscribe((change) => this.#follow(change));
    this.#arrange();
    this.focus(sheet.selected);
  }

  // MathLive also restores the old caret after the embedding tab regains
  // focus. Treat that delayed event like its second focus after a click.
  guardPreviousFocus() {
    const id = this.sheet.selected;
    this.#unsettled.add(id);
    setTimeout(() => this.#unsettled.delete(id), SECOND_FOCUS_MS * 2);
  }

  focus(id) {
    const row = this.#rows.get(id);
    if (!row) return;
    this.#wanted = id;
    focusField(row.field);
    row.element.scrollIntoView({block: "nearest"});
  }

  // Puts LaTeX at the caret of the selected line; #@ takes what is before it.
  insert(latex) {
    const row = this.#rows.get(this.sheet.selected);
    const {field} = row;
    focusField(field);
    row.caret = field.position;
    if (latex.startsWith("\\frac")) selectFunctionBefore(field);
    field.insert(latex, {format: "latex", selectionMode: "placeholder"});
    this.settle();
  }

  // A key of the math keyboard that moves the caret or deletes.
  command(name) {
    const row = this.#rows.get(this.sheet.selected);
    focusField(row.field);
    row.caret = row.field.position;
    row.field.executeCommand(name);
    this.settle();
  }

  insertIntegral() {
    insertIntegral(this.#rows.get(this.sheet.selected).field);
  }

  // Shows parts under the formula: {latex}, {number} or {text, bad?}, with an
  // action's name for a button that calls onAction(id, action). No parts show
  // nothing. With `hold` the answer keeps its height, so that the lines below stay
  // where they are during a drag or a calculation. An answer that is there already
  // is left alone: every line is answered again with each key.
  setAnswer(id, parts, hold = false) {
    const row = this.#rows.get(id);
    row.element.classList.remove("stale");
    if (!hold) row.answer.style.minHeight = "";
    else row.answer.style.minHeight ||= `${row.answer.offsetHeight}px`;
    const shown = JSON.stringify(parts);
    if (row.shown === shown) return;
    row.shown = shown;
    row.answer.replaceChildren(...parts.map(({latex, number, text, bad, action}) => {
      const part = document.createElement("div");
      if (latex) part.append(formula(latex));
      else if (number) {
        part.className = "live";
        part.textContent = number;
      } else {
        part.className = bad ? "note bad" : "note";
        part.textContent = text;
      }
      if (action) {
        const name = action === "cancel" ? "Cancel" : "Calculate";
        const press = button("button small", "");
        press.textContent = name;
        press.addEventListener("click", () => this.onAction(id, action));
        part.append(press);
      }
      return part;
    }));
    drawFormulas(row.answer);
  }

  // The answer belongs to the formula before the last key.
  setStale(id) {
    this.#rows.get(id).element.classList.add("stale");
  }

  // What is wrong with a line; "" when nothing is. Letters that only miss a value
  // get a button for it.
  setMessage(id, text, missing = []) {
    const {message} = this.#rows.get(id);
    message.textContent = text;
    if (!text || !missing.length) return;
    const press = button("button small", "");
    press.textContent = missing.length > 1 ? "Add sliders" : "Add a slider";
    press.addEventListener("click", () => this.onAction(id, "define"));
    message.append(press);
  }

  // The slider of a line that gives a number a name; a null value shows none.
  setSlider(id, name, value) {
    this.#rows.get(id).slider.show(name, value, this.sheet.line(id).range);
  }

  // The lines as the reader wants them.
  texts() {
    return this.sheet.lines.map(({id, latex, constants}) => ({
      id, latex, ascii: latex ? fieldText(this.#rows.get(id).field) : "",
      constants: Object.fromEntries(
        Object.entries(constants ?? {}).map(([letter, {value}]) => [letter, value]))}));
  }

  // A line without a graph, such as a = 2, has no colour dot.
  setGraphed(id, graphed) {
    this.#rows.get(id).element.classList.toggle("no-graph", !graphed);
  }

  // An integral without limits also draws its antiderivative, which has its own switch.
  setPrimitive(id, drawn) {
    this.#rows.get(id).element.classList.toggle("has-primitive", drawn);
  }

  // The ends of the slope field, for dy/dx = ... only.
  setDomain(id, visible) {
    this.#rows.get(id).domain.show(visible, this.sheet.line(id).domain);
  }

  // The sliders for x and y in an integral over another letter: {x: number}.
  setConstants(id, values) {
    const row = this.#rows.get(id);
    for (const letter of Object.keys(values)) {
      if (row.constants.has(letter)) continue;
      const slider = new Slider({
        letter,
        onMove: (text) => this.onSlide(`${id}:${letter}`, text),
        onDone: () => this.sheet.drop(),
        onRange: (range) => this.sheet.setRange(id, range, letter),
      });
      row.constants.set(letter, slider);
      row.slider.element.after(slider.element);
    }
    for (const [letter, slider] of row.constants) {
      slider.show(letter, values[letter] ?? null, this.sheet.line(id).constants?.[letter]?.range);
    }
  }

  // A field shows another text than what was typed into it.
  #write(id) {
    const row = this.#rows.get(id);
    row.field.setValue(this.sheet.line(id).latex, {silenceNotifications: true});
    row.typed = row.field.value;
  }

  // Tells the sheet what stands in a field. The caret is that from before the key.
  #tell(id) {
    const row = this.#rows.get(id);
    // MathLive may write what it was given in another way; nobody typed that.
    if (!row || row.field.value === row.typed) return;
    row.typed = row.field.value;
    this.sheet.edit(id, row.typed, row.caret);
  }

  // What was typed just now, which MathLive reports a little later.
  settle() {
    this.#tell(this.sheet.selected);
  }

  #follow({type, id, caret, changed}) {
    this.#arrange();
    if (type === "drag") this.#write(id);
    if (type === "undo") {
      changed.forEach((line) => this.#write(line));
      const {field} = this.#rows.get(id);
      field.position = Math.min(caret ?? field.lastOffset, field.lastOffset);
    }
    if (["add", "remove", "undo", "select", "clear"].includes(type)) {
      const field = this.#rows.get(this.sheet.selected).field;
      if (document.activeElement !== field) this.focus(this.sheet.selected);
    }
  }

  #arrange() {
    const {sheet, element} = this;
    for (const [id, row] of this.#rows) {
      if (sheet.line(id)) continue;
      this.#rows.delete(id);
      letGo(row.field);
      row.element.remove();
    }
    let place = element.firstChild;
    sheet.lines.forEach((line, index) => {
      const row = this.#rows.get(line.id) || this.#newRow(line);
      if (row.element === place) place = place.nextSibling;
      else element.insertBefore(row.element, place);
      this.#show(row, line, index + 1);
    });
  }

  #show(row, line, number) {
    row.element.classList.toggle("selected", line.id === this.sheet.selected);
    row.element.classList.toggle("hidden-graph", line.hidden);
    row.number.textContent = number;
    row.number.setAttribute("aria-label", "Move line " + number);
    row.field.setAttribute("aria-label", `Line ${number}`);
    row.dot.setAttribute("aria-label", `${line.hidden ? "Show" : "Hide"} the graph of line ${number}`);
    row.dot.title = line.hidden ? "Show the graph" : "Hide the graph";
    const primitive = `${line.hiddenPrimitive ? "Show" : "Hide"} the antiderivative`;
    row.element.classList.toggle("hidden-primitive", line.hiddenPrimitive);
    row.second.setAttribute("aria-label", `${primitive} of line ${number}`);
    row.second.title = `${primitive} (dashed)`;
    row.remove.setAttribute("aria-label", `Remove line ${number}`);
  }

  #newRow(line) {
    const {sheet} = this;
    const {id} = line;
    const element = document.createElement("div");
    element.className = "line";
    element.style.setProperty("--color", line.color);

    const gutter = document.createElement("div");
    gutter.className = "gutter";
    const number = document.createElement("span");
    this.#handle(number, element, id);
    const dot = button("dot");
    dot.addEventListener("click", () => sheet.toggle(id));
    const second = button("dot second");
    second.addEventListener("click", () => sheet.togglePrimitive(id));
    gutter.append(number, dot, second);

    const content = document.createElement("div");
    content.className = "content";
    const field = this.#newField(line);
    const answer = document.createElement("div");
    answer.className = "answer";
    const message = document.createElement("div");
    message.className = "message";
    message.id = `message-${id}`;
    field.setAttribute("aria-describedby", message.id);
    const slider = new Slider({
      onMove: (text) => this.onSlide(id, text),
      onDone: () => sheet.drop(),
      onRange: (range) => sheet.setRange(id, range),
    });
    const domain = new DomainBoxes((typed) => sheet.setDomain(id, typed));
    content.append(field, slider.element, domain.element, answer, message);

    const remove = button("remove");
    remove.innerHTML = CROSS;
    remove.title = "Remove this line";
    remove.addEventListener("click", () => sheet.remove(id));

    element.append(gutter, content, remove);
    const row = {element, number, dot, second, domain, field, slider, constants: new Map(), answer, shown: "[]", message, remove,
      typed: field.value, caret: null};
    this.#rows.set(id, row);
    field.addEventListener("mount", () => {
      if (sheet.line(id)?.latex === row.typed) row.typed = field.value;
    }, {once: true});
    return row;
  }

  #handle(handle, row, id) {
    const {sheet, element} = this;
    handle.className = "line-number";
    handle.title = "Drag to reorder, or use the up and down arrows";
    handle.tabIndex = 0;
    const index = () => sheet.lines.findIndex(line => line.id === id);
    handle.onkeydown = event => {
      if (!["ArrowUp", "ArrowDown"].includes(event.key)) return;
      event.preventDefault();
      sheet.move(id, index() + (event.key === "ArrowUp" ? -1 : 1));
      handle.focus();
    };
    handle.onpointerdown = start => {
      if (start.button !== 0 || sheet.dragging) return;
      start.preventDefault();
      this.settle();
      handle.setPointerCapture(start.pointerId);
      const rows = sheet.lines.map(line => this.#rows.get(line.id).element);
      let marker, target = index(), frame, y = start.clientY;
      const clear = () => marker?.classList.remove("drop-before", "drop-after");
      const position = () => {
        clear();
        const box = element.getBoundingClientRect();
        const speed = y < box.top + 20 ? -9 : y > box.bottom - 20 ? 9 : 0;
        if (speed) element.scrollTop += speed;
        const next = rows.findIndex(item => y < item.getBoundingClientRect().bottom);
        target = next < 0 ? rows.length - 1 : next;
        marker = rows[target];
        if (target !== index()) marker.classList.add(target < index() ? "drop-before" : "drop-after");
        if (speed) frame = requestAnimationFrame(position);
      };
      handle.onpointermove = event => {
        y = event.clientY;
        row.classList.add("moving");
        cancelAnimationFrame(frame);
        position();
      };
      handle.onlostpointercapture = () => {
        cancelAnimationFrame(frame);
        clear();
        row.classList.remove("moving");
        handle.onpointermove = handle.onpointerup = handle.onlostpointercapture = null;
      };
      handle.onpointerup = event => {
        const box = element.getBoundingClientRect();
        handle.onlostpointercapture();
        if (event.clientX >= box.left && event.clientX <= box.right) sheet.move(id, target);
      };
    };
  }

  #newField(line) {
    const {sheet} = this;
    const {id} = line;
    const field = new window.MathfieldElement();
    field.mathVirtualKeyboardPolicy = "manual";
    field.value = line.latex;
    field.addEventListener("mount", () => improveTyping(field), {once: true});
    field.addEventListener("focusin", () => {
      // If the caret has moved on, a second focus must not pull it back.
      if (this.#unsettled.has(id) && this.#wanted !== id && this.#rows.has(this.#wanted)) {
        focusField(this.#rows.get(this.#wanted).field);
        return;
      }
      // This timer starts after MathLive's own, so it also ends after it.
      this.#unsettled.add(id);
      setTimeout(() => this.#unsettled.delete(id), SECOND_FOCUS_MS);
      this.#wanted = id;
      sheet.select(id);
    });
    field.addEventListener("input", () => {
      this.#tell(id);
      // MathLive replaces shortcuts such as "int" just after this event.
      setTimeout(() => {
        completeIntegral(field);
        completeSlope(field);
        this.#tell(id);
      });
    });
    field.addEventListener("pointerdown", () => {
      this.#wanted = id;
      focusField(field);
    }, {capture: true});
    // Before MathLive sees the key.
    field.addEventListener("keydown", (event) => this.#key(event, field, id), {capture: true});
    return field;
  }

  // Up and Down first move inside a fraction, an exponent or an integral's limits.
  #movesInside(field, up) {
    const at = field.position;
    if (!field.getElementInfo(at)?.depth) return false;
    field.executeCommand(up ? "moveUp" : "moveDown");
    return field.position !== at;
  }

  #key(event, field, id) {
    const {sheet} = this;
    if (event.metaKey || event.ctrlKey || event.altKey || event.isComposing) return;
    // MathLive reports a change a little later; act on what is there now.
    completeIntegral(field);
    completeSlope(field);
    this.#tell(id);
    this.#rows.get(id).caret = field.position;
    let done = false;
    if (event.key === "Enter") {
      sheet.add(id);
      done = true;
    } else if (event.key === "Backspace" && !field.value && sheet.lines.length > 1) {
      const above = sheet.neighbour(id, -1);
      if (above) sheet.select(above);
      sheet.remove(id);
      done = true;
    } else if (event.key === "Tab" && !event.shiftKey) {
      done = handleTab(field);
    } else if ((event.key === "ArrowUp" || event.key === "ArrowDown") && !event.shiftKey) {
      const up = event.key === "ArrowUp";
      const next = sheet.neighbour(id, up ? -1 : 1);
      if (next && !this.#movesInside(field, up)) sheet.select(next);
      done = true;
    } else {
      leaveDerivative(field, event);
      done = handleTyping(field, event);
    }
    if (!done && event.key === "Tab") this.#wanted = null;
    if (!done) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }
}
