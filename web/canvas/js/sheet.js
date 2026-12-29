// The lines of the sheet, without any page. Views subscribe to its changes.
import {COLORS} from "./colors.js";

const isRange = (range) => Array.isArray(range) && range.length === 2
  && range.every(Number.isFinite) && range[0] < range[1];

// Typing without a pause is undone in one step, but not more of it than this.
const PAUSE_MS = 600;
const BURST_MS = 1500;
const MOST_STEPS = 200;

// What was typed as the ends of a slope field: {x: [text, text], y: [text, text]}.
const isDomain = (domain) => ["x", "y"].every((axis) => Array.isArray(domain?.[axis])
  && domain[axis].length === 2 && domain[axis].every((end) => typeof end === "string" && end.length < 40));

export class Sheet {
  #nextId = 1;
  // The sheet before each change, in the order of the changes: {kind, lines, selected,
  // caret, began, last}. Undo goes back through #before, redo through #after.
  #before = [];
  #after = [];
  #dragged = null;
  // Inside together(): the changes count as one.
  #joined = false;
  #listeners = [];

  // `saved` is what toJSON gave earlier. Whatever does not fit is left out.
  constructor(saved = null, clock = Date.now) {
    this.clock = clock;
    this.lines = [];
    for (const line of Array.isArray(saved?.lines) ? saved.lines : []) {
      if (typeof line?.latex !== "string") continue;
      const {latex, color, range, method, delta, engine, constants} = line;
      const restored = {...this.#newLine(), latex, hidden: line.hidden === true};
      // The antiderivative was hidden together with its function before it had a switch.
      restored.hiddenPrimitive = (line.hiddenPrimitive ?? line.hidden) === true;
      if (isDomain(line.domain)) restored.domain = line.domain;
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
      lines: this.lines.map(({
        latex, color, hidden, hiddenPrimitive, range, method, delta, engine, constants, domain}) => (
        {latex, color, hidden, hiddenPrimitive, range, method, delta, engine, constants, domain})),
      selected: this.#index(this.selected),
    };
  }

  get isEmpty() {
    return this.lines.every((line) => !line.latex);
  }

  // Park undo history with the lines. IDs stay unique across sheets so that
  // delayed solver replies cannot attach to a different formula.
  switchTo(entry) {
    this.#dragged = null;
    if (entry.session) {
      const {lines, selected, before, after} = entry.session;
      this.lines = lines;
      this.selected = selected;
      this.#before = before;
      this.#after = after;
    } else {
      const restored = new Sheet(entry.sheet);
      const selected = restored.lines.findIndex(line => line.id === restored.selected);
      this.lines = restored.lines.map(line => ({...line, id:this.#nextId++}));
      this.selected = this.lines[selected].id;
      this.#before = [];
      this.#after = [];
    }
    this.#announce("clear", this.selected);
  }

  park() {
    return {lines:this.lines, selected:this.selected, before:this.#before, after:this.#after};
  }

  move(id, target) {
    const from = this.#index(id);
    if (this.dragging || from < 0 || !Number.isInteger(target) || target < 0
        || target >= this.lines.length || target === from) return;
    this.#remember("move");
    const [line] = this.lines.splice(from, 1);
    this.lines.splice(target, 0, line);
    this.#announce("move", id);
  }

  // An empty sheet.
  clear() {
    if (!this.isEmpty) this.#remember("clear");
    this.#dragged = null;
    this.lines = [];
    this.lines.push(this.#newLine());
    this.selected = this.lines[0].id;
    this.#announce("clear", this.selected);
  }

  get canUndo() {
    return this.#before.length > 0;
  }

  get canRedo() {
    return this.#after.length > 0;
  }

  // Calls fn({type, id}) after each change; after an undo or redo also with
  // {caret, changed}: where the caret was, and the lines with another text.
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
    this.#remember("insert");
    const line = {...this.#newLine(), latex};
    this.lines.splice(this.#index(afterId) + 1, 0, line);
    this.#announce("insert", line.id);
    return line;
  }

  // caret: where it was before, for Undo.
  edit(id, latex, caret = null) {
    const line = this.line(id);
    if (!line || line.latex === latex) return;
    const last = this.#before.at(-1);
    const now = this.clock();
    if (last?.kind === `edit ${id}` && !this.#after.length
      && now - last.last < PAUSE_MS && now - last.began < BURST_MS) last.last = now;
    else this.#remember(`edit ${id}`, {selected: id, caret});
    line.latex = latex;
    this.#announce("edit", id);
  }

  get dragging() {
    return this.#dragged !== null;
  }

  // The text of a line while its number is dragged; drop() ends the drag.
  drag(id, latex) {
    const line = this.line(id);
    if (!line) return;
    this.#dragged ??= {id, before: this.#picture({selected: id})};
    line.latex = latex;
    this.#announce("drag", id);
  }

  // The value of x or y in an integral over another letter, while it is dragged.
  dragConstant(id, letter, value) {
    const line = this.line(id);
    if (!line) return;
    this.#dragged ??= {id, before: this.#picture({selected: id})};
    line.constants = {...line.constants, [letter]: {...line.constants?.[letter], value}};
    this.#announce("drag", id);
  }

  setConstant(id, letter, value) {
    this.#remember("constant", {selected: id});
    const line = this.line(id);
    line.constants = {...line.constants, [letter]: {...line.constants?.[letter], value}};
    this.#announce("constant", id);
  }

  drop() {
    if (!this.#dragged) return;
    const {id, before} = this.#dragged;
    this.#dragged = null;
    // Several short moves in a row, as with the arrow keys, are one step back.
    const kind = `drag ${id}`;
    const again = this.#before.at(-1)?.kind === kind && !this.#after.length;
    const [now, then] = [this.line(id), before.lines.find((line) => line.id === id)];
    const changed = now && then
      && (now.latex !== then.latex || now.constants !== then.constants);
    if (!again && changed) this.#keep({...before, kind});
    this.#announce("drop", id);
  }

  // How an integral is solved: {method, delta, engine}. delta is the step size of a
  // fixed rule ("" for the usual one), and engine the only one that Auto may use.
  setMethod(id, {method, delta, engine}) {
    this.#remember("method", {selected: id});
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

  // The antiderivative of an integral without limits has a graph of its own.
  togglePrimitive(id) {
    const line = this.line(id);
    if (!line) return;
    line.hiddenPrimitive = !line.hiddenPrimitive;
    this.#announce("toggle", id);
  }

  // Where the slope field of dy/dx = ... is drawn, as typed (domain.js).
  setDomain(id, domain) {
    const line = this.line(id);
    if (!line || JSON.stringify(line.domain) === JSON.stringify(domain)) return;
    this.#remember("domain", {selected: id});
    line.domain = domain;
    this.#announce("domain", id);
  }

  select(id) {
    if (this.selected === id || !this.line(id)) return;
    this.selected = id;
    this.#announce("select", id);
  }

  remove(id) {
    const index = this.#index(id);
    if (index < 0) return;
    if (this.lines[index].latex) this.#remember("remove", {selected: id});
    this.lines.splice(index, 1);
    // There is always somewhere to type.
    if (!this.lines.length) this.lines.push(this.#newLine());
    if (this.selected === id) {
      this.selected = this.lines[Math.min(index, this.lines.length - 1)].id;
    }
    this.#announce("remove", id);
  }

  // Makes the changes inside change() one step for Undo.
  together(change) {
    this.#remember("together");
    this.#joined = true;
    try {
      change();
    } finally {
      this.#joined = false;
    }
  }

  // Takes back the last change, whatever it was. False when there is none.
  undo() {
    return this.#go(this.#before, this.#after);
  }

  // Makes the change again that was undone last.
  redo() {
    return this.#go(this.#after, this.#before);
  }

  #go(from, to) {
    if (this.dragging) return false;
    const goal = from.pop();
    if (!goal) return false;
    // Afterwards the line that changes is selected, here as there.
    to.push({...this.#picture(), kind: "", last: 0, began: 0});
    const now = new Map(this.lines.map((line) => [line.id, line]));
    // What is hidden and how far a slider goes are not changes to the sheet.
    this.lines = goal.lines.map((line) => {
      const {hidden, hiddenPrimitive, range} = now.get(line.id) ?? line;
      return {...line, hidden, hiddenPrimitive, ...(range && {range})};
    });
    this.selected = goal.selected;
    const changed = this.lines.filter((line) => now.get(line.id)?.latex !== line.latex);
    this.#announce("undo", this.selected, {caret: goal.caret, changed: changed.map(({id}) => id)});
    return true;
  }

  #picture({selected = this.selected, caret = null} = {}) {
    return {lines: this.lines.map((line) => ({...line})), selected, caret};
  }

  // Before a change.
  #remember(kind, where) {
    if (this.#joined) return;
    const now = this.clock();
    this.#keep({...this.#picture(where), kind, began: now, last: now});
  }

  #keep(before) {
    this.#before.push(before);
    if (this.#before.length > MOST_STEPS) this.#before.shift();
    this.#after = [];
  }

  #index(id) {
    return this.lines.findIndex((line) => line.id === id);
  }

  #newLine() {
    return {id: this.#nextId++, latex: "", color: this.#freeColor(), hidden: false, hiddenPrimitive: false};
  }

  // The first colour with the fewest lines.
  #freeColor() {
    const count = (color) => (this.lines || []).filter((line) => line.color === color).length;
    const counts = COLORS.map(count);
    return COLORS[counts.indexOf(Math.min(...counts))];
  }

  #announce(type, id, more) {
    for (const fn of this.#listeners) fn({type, id, ...more});
  }
}
