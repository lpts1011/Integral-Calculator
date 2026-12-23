// The lines of the sheet, without any page. Views subscribe to its changes.
import {COLORS} from "./colors.js";

export class Sheet {
  #nextId = 1;
  #removed = [];
  #listeners = [];

  constructor() {
    this.lines = [this.#newLine()];
    this.selected = this.lines[0].id;
  }

  get canUndo() {
    return this.#removed.length > 0;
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

  edit(id, latex) {
    const line = this.line(id);
    if (!line || line.latex === latex) return;
    line.latex = latex;
    this.#announce("edit", id);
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
    if (line.latex) this.#removed.push({line, index});
    // There is always somewhere to type.
    if (!this.lines.length) this.lines.push(this.#newLine());
    if (this.selected === id) {
      this.selected = this.lines[Math.min(index, this.lines.length - 1)].id;
    }
    this.#announce("remove", id);
  }

  // Brings back the line removed last. False when there is none.
  undo() {
    const last = this.#removed.pop();
    if (!last) return false;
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
