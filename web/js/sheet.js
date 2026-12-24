// The lines of the sheet, without any page. Views subscribe to its changes.
import {COLORS} from "./colors.js";

const isRange = (range) => Array.isArray(range) && range.length === 2
  && range.every(Number.isFinite) && range[0] < range[1];

export class Sheet {
  #nextId = 1;
  // What Undo brings back: {line, index} for a removed line, and {id, latex}
  // for the text of a line before it was dragged.
  #undone = [];
  #dragged = null;
  #listeners = [];

  // `saved` is what toJSON gave earlier. Whatever does not fit is left out.
  constructor(saved = null) {
    this.lines = [];
    for (const line of Array.isArray(saved?.lines) ? saved.lines : []) {
      if (typeof line?.latex !== "string") continue;
      const {latex, color, range, method, delta, engine, constants} = line;
      const restored = {...this.#newLine(), latex, hidden: line.hidden === true};
      if (COLORS.includes(color)) restored.color = color;
      if (isRange(range)) restored.range = range;
      if (typeof method === "string") restored.method = method;
      if (typeof delta === "string") restored.delta = delta;
      if (typeof engine === "string") restored.engine = engine;
      for (const letter of ["x", "y"]) {
        const {value, range: ends} = constants?.[letter] ?? {};
        if (typeof value !== "string" || !Number.isFinite(Number(value))) continue;
        restored.constants = {
          ...restored.constants, [letter]: {value, ...(isRange(ends) && {range: ends})}};
      }
      this.lines.push(restored);
    }
    if (!this.lines.length) this.lines.push(this.#newLine());
    this.selected = (this.lines[saved?.selected] ?? this.lines[0]).id;
  }

  toJSON() {
    return {
      lines: this.lines.map(({latex, color, hidden, range, method, delta, engine, constants}) => (
        {latex, color, hidden, range, method, delta, engine, constants})),
      selected: this.#index(this.selected),
    };
  }

  get isEmpty() {
    return this.lines.every((line) => !line.latex);
  }

  // An empty sheet. This is asked about first, so it cannot be undone.
  clear() {
    this.#undone = [];
    this.#dragged = null;
    this.lines = [];
    this.lines.push(this.#newLine());
    this.selected = this.lines[0].id;
    this.#announce("clear", this.selected);
  }

  get canUndo() {
    return this.#undone.length > 0;
  }

  // Calls fn({type, id}) after each change.
  subscribe(fn) {
    this.#listeners.push(fn);
  }

  line(id) {
    return this.lines.find((line) => line.id === id) || null;
  }

  // The id of the line `step` places below (or above, if negative), or null.
  neighbour(id, step) {
    return this.lines[this.#index(id) + step]?.id ?? null;
  }

  add(afterId = this.lines.at(-1).id) {
    const line = this.#newLine();
    this.lines.splice(this.#index(afterId) + 1, 0, line);
    this.selected = line.id;
    this.#announce("add", line.id);
    return line;
  }

  // Puts a line below another without moving the selection.
  insert(afterId, latex) {
    const line = {...this.#newLine(), latex};
    this.lines.splice(this.#index(afterId) + 1, 0, line);
    this.#announce("insert", line.id);
    return line;
  }

  edit(id, latex) {
    const line = this.line(id);
    if (!line || line.latex === latex) return;
    line.latex = latex;
    // Undo must not throw away what has been typed since a drag.
    this.#undone = this.#undone.filter((item) => item.line || item.id !== id);
    this.#announce("edit", id);
  }

  get dragging() {
    return this.#dragged !== null;
  }

  // The text of a line while its number is dragged; drop() ends the drag.
  drag(id, latex) {
    const line = this.line(id);
    if (!line) return;
    this.#dragged ??= {id, latex: line.latex, constants: line.constants};
    line.latex = latex;
    this.#announce("drag", id);
  }

  // The value of x or y in an integral over another letter, while it is dragged.
  dragConstant(id, letter, value) {
    const line = this.line(id);
    if (!line) return;
    this.#dragged ??= {id, latex: line.latex, constants: line.constants};
    line.constants = {...line.constants, [letter]: {...line.constants?.[letter], value}};
    this.#announce("drag", id);
  }

  setConstant(id, letter, value) {
    const line = this.line(id);
    line.constants = {...line.constants, [letter]: {...line.constants?.[letter], value}};
    this.#announce("constant", id);
  }

  drop() {
    const before = this.#dragged;
    if (!before) return;
    this.#dragged = null;
    const last = this.#undone.at(-1);
    // Several short moves in a row, as with the arrow keys, are one step back.
    const again = last && !last.line && last.id === before.id;
    const line = this.line(before.id);
    const changed = line
      && (line.latex !== before.latex || line.constants !== before.constants);
    if (!again && changed) {
      this.#undone.push(before);
    }
    this.#announce("drop", before.id);
  }

  // How an integral is solved: {method, delta, engine}. delta is the step size of a
  // fixed rule ("" for the usual one), and engine the only one that Auto may use.
  setMethod(id, {method, delta, engine}) {
    Object.assign(this.line(id), {method, delta, engine});
    this.#announce("method", id);
  }

  // The ends of a line's slider, or of that for its constant, once they are typed.
  setRange(id, range, letter) {
    const line = this.line(id);
    if (letter) line.constants = {...line.constants, [letter]: {...line.constants[letter], range}};
    else line.range = range;
    this.#announce("range", id);
  }

  toggle(id) {
    const line = this.line(id);
    if (!line) return;
    line.hidden = !line.hidden;
    this.#announce("toggle", id);
  }

  select(id) {
    if (this.selected === id || !this.line(id)) return;
    this.selected = id;
    this.#announce("select", id);
  }

  remove(id) {
    const index = this.#index(id);
    if (index < 0) return;
    const [line] = this.lines.splice(index, 1);
    if (line.latex) this.#undone.push({line, index});
    // There is always somewhere to type.
    if (!this.lines.length) this.lines.push(this.#newLine());
    if (this.selected === id) {
      this.selected = this.lines[Math.min(index, this.lines.length - 1)].id;
    }
    this.#announce("remove", id);
  }

  // Takes back the last removal or drag. False when there is none.
  undo() {
    const last = this.#undone.pop();
    if (!last) return false;
    if (!last.line) {
      const line = this.line(last.id);
      if (!line) return this.undo();
      line.latex = last.latex;
      line.constants = last.constants;
      this.selected = line.id;
      this.#announce("revert", line.id);
      return true;
    }
    // The empty line that stood in for it goes away again.
    if (this.lines.length === 1 && !this.lines[0].latex) this.lines.pop();
    this.lines.splice(last.index, 0, last.line);
    this.selected = last.line.id;
    this.#announce("restore", last.line.id);
    return true;
  }

  #index(id) {
    return this.lines.findIndex((line) => line.id === id);
  }

  #newLine() {
    return {id: this.#nextId++, latex: "", color: this.#freeColor(), hidden: false};
  }

  // The first colour with the fewest lines.
  #freeColor() {
    const count = (color) => (this.lines || []).filter((line) => line.color === color).length;
    const counts = COLORS.map(count);
    return COLORS[counts.indexOf(Math.min(...counts))];
  }

  #announce(type, id) {
    for (const fn of this.#listeners) fn({type, id});
  }
}
