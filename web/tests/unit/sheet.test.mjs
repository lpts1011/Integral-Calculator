import assert from "node:assert/strict";
import {test} from "node:test";
import {COLORS} from "../../canvas/js/colors.js";
import {Sheet} from "../../canvas/js/sheet.js";

const texts = (sheet) => sheet.lines.map((line) => line.latex);

// As after a visit before: there is nothing to undo yet. time.now is the clock.
const time = {now: 0};
const filled = (...latex) =>
  new Sheet({lines: latex.map((text) => ({latex: text})), selected: latex.length - 1}, () => time.now);

test("starts with one empty selected line", () => {
  const sheet = new Sheet();
  assert.deepEqual(texts(sheet), [""]);
  assert.equal(sheet.selected, sheet.lines[0].id);
  assert.equal(sheet.lines[0].color, COLORS[0]);
  assert.equal(sheet.lines[0].hidden, false);
});

test("add puts a line after the given one and selects it", () => {
  const sheet = filled("a", "b");
  const line = sheet.add(sheet.lines[0].id);
  assert.equal(sheet.lines[1], line);
  assert.equal(sheet.selected, line.id);
  assert.deepEqual(texts(sheet), ["a", "", "b"]);
});

test("colours follow the fixed order and a freed one is used before any repeats", () => {
  const sheet = filled("1", "2", "3");
  assert.deepEqual(sheet.lines.map((line) => line.color), COLORS.slice(0, 3));
  sheet.remove(sheet.lines[1].id);
  assert.equal(sheet.add().color, COLORS[1]);
  while (sheet.lines.length < COLORS.length) sheet.add();
  assert.equal(new Set(sheet.lines.map((line) => line.color)).size, COLORS.length);
  assert.equal(sheet.add().color, COLORS[0]);
});

test("edit keeps the line's id and colour", () => {
  const sheet = filled("a");
  const {id, color} = sheet.lines[0];
  sheet.edit(id, "b");
  assert.deepEqual(sheet.lines[0], {id, color, latex: "b", hidden: false, hiddenPrimitive: false});
});

test("remove selects the next line, or the one before at the end", () => {
  const sheet = filled("a", "b", "c");
  sheet.remove(sheet.lines[1].id);
  assert.equal(sheet.selected, sheet.lines[1].id);
  sheet.remove(sheet.lines[1].id);
  assert.equal(sheet.selected, sheet.lines[0].id);
});

test("removing a line that is not selected leaves the selection alone", () => {
  const sheet = filled("a", "b", "c");
  sheet.remove(sheet.lines[0].id);
  assert.equal(sheet.selected, sheet.lines[1].id);
});

test("removing the only line leaves a new empty one", () => {
  const sheet = filled("a");
  sheet.remove(sheet.lines[0].id);
  assert.deepEqual(texts(sheet), [""]);
  assert.equal(sheet.selected, sheet.lines[0].id);
});

test("removed lines come back one at a time, as they were", () => {
  const sheet = filled("a", "b", "c", "d");
  sheet.toggle(sheet.lines[1].id);
  const before = structuredClone(sheet.lines);
  for (const index of [1, 2, 0]) sheet.remove(sheet.lines[index].id);
  assert.deepEqual(texts(sheet), ["c"]);
  assert.equal(sheet.undo(), true);
  assert.deepEqual(texts(sheet), ["a", "c"]);
  sheet.undo();
  sheet.undo();
  assert.deepEqual(sheet.lines, before);
  assert.equal(sheet.canUndo, false);
  assert.equal(sheet.undo(), false);
});

test("undo after removing the only line replaces the empty line", () => {
  const sheet = filled("a");
  sheet.remove(sheet.lines[0].id);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a"]);
});

test("changes are undone in their order, the last one first, and made again", () => {
  const sheet = filled("a", "b");
  const [first, second] = sheet.lines.map(({id}) => id);
  sheet.edit(second, "b+1");
  sheet.remove(first);
  // The line that is left must not change instead of the removed one coming back.
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a", "b+1"]);
  assert.equal(sheet.selected, first);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a", "b"]);
  assert.equal(sheet.undo(), false);
  sheet.redo();
  assert.deepEqual(texts(sheet), ["a", "b+1"]);
  sheet.redo();
  assert.deepEqual(texts(sheet), ["b+1"]);
  assert.equal(sheet.canRedo, false);
  assert.equal(sheet.redo(), false);
  sheet.undo();
  sheet.edit(second, "c");
  assert.equal(sheet.canRedo, false);
});

test("typing without a pause is one step, with one it is two, and a long text several", () => {
  const sheet = filled("");
  const {id} = sheet.lines[0];
  const type = (text, wait) => {
    time.now += wait;
    sheet.edit(id, text, text.length - 1);
  };
  type("x", 0);
  type("x+", 100);
  type("x+1", 100);
  type("x+12", 5000);
  const seen = [];
  sheet.subscribe(({type: kind, caret, changed}) => seen.push([kind, caret, changed]));
  sheet.undo();
  assert.deepEqual(texts(sheet), ["x+1"]);
  assert.deepEqual(seen, [["undo", 3, [id]]]);
  sheet.undo();
  assert.deepEqual(texts(sheet), [""]);
  for (let i = 1; i <= 40; i += 1) type("1".repeat(i), 100);
  sheet.undo();
  assert.ok(texts(sheet)[0].length > 20);
});

test("an emptied sheet comes back whole", () => {
  const sheet = filled("a", "b", "c");
  const before = structuredClone(sheet.lines);
  sheet.clear();
  assert.deepEqual(texts(sheet), [""]);
  sheet.undo();
  assert.deepEqual(sheet.lines, before);
  assert.equal(sheet.canUndo, false);
  const empty = filled("");
  empty.clear();
  assert.equal(empty.canUndo, false);
});

test("several changes made together are one step", () => {
  const sheet = filled("");
  sheet.together(() => {
    const line = sheet.insert(sheet.lines[0].id, "a=2");
    sheet.insert(line.id, "y=a");
    sheet.setMethod(line.id, {method: "Simpson"});
    sheet.remove(sheet.lines[0].id);
  });
  assert.deepEqual(texts(sheet), ["a=2", "y=a"]);
  sheet.undo();
  assert.deepEqual(texts(sheet), [""]);
  assert.equal(sheet.canUndo, false);
});

test("undo leaves alone what is hidden and how far a slider goes", () => {
  const sheet = filled("a=1", "b");
  const {id} = sheet.lines[0];
  sheet.edit(id, "a=2");
  sheet.toggle(id);
  sheet.setRange(id, [0, 5]);
  sheet.undo();
  assert.equal(sheet.lines[0].latex, "a=1");
  assert.equal(sheet.lines[0].hidden, true);
  assert.deepEqual(sheet.lines[0].range, [0, 5]);
});

test("removing an empty line is not something to undo", () => {
  const sheet = filled("a", "");
  sheet.remove(sheet.lines[1].id);
  assert.equal(sheet.canUndo, false);
});

test("a line can be put below another without selecting it", () => {
  const sheet = filled("y=a", "b");
  const {selected} = sheet;
  sheet.insert(sheet.lines[0].id, "a=1");
  assert.deepEqual(texts(sheet), ["y=a", "a=1", "b"]);
  assert.equal(sheet.selected, selected);
});

test("a drag is undone in one step, together with the ones just before it", () => {
  const sheet = filled("a=1", "b");
  const {id} = sheet.lines[0];
  for (const text of ["a=2", "a=3"]) sheet.drag(id, text);
  assert.equal(sheet.dragging, true);
  sheet.drop();
  assert.equal(sheet.dragging, false);
  sheet.drag(id, "a=4");
  sheet.drop();
  sheet.drop();
  assert.deepEqual(texts(sheet), ["a=4", "b"]);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=1", "b"]);
  assert.equal(sheet.canUndo, false);
});

test("a drag that ends where it began is nothing to undo", () => {
  const sheet = filled("a=1");
  sheet.drag(sheet.lines[0].id, "a=2");
  sheet.drag(sheet.lines[0].id, "a=1");
  sheet.drop();
  assert.equal(sheet.canUndo, false);
});

test("a drag and what is typed after it are two steps", () => {
  const sheet = filled("a=1", "b");
  const {id} = sheet.lines[0];
  sheet.drag(id, "a=2");
  // Not in the middle of a drag.
  assert.equal(sheet.undo(), false);
  sheet.drop();
  sheet.edit(id, "a=25");
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=2", "b"]);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=1", "b"]);
  // A line that was dragged and then removed comes back first, then its old text.
  sheet.drag(id, "a=3");
  sheet.drop();
  sheet.remove(id);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=3", "b"]);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=1", "b"]);
});

test("neighbour finds the line above or below", () => {
  const sheet = filled("a", "b");
  const [first, second] = sheet.lines;
  assert.equal(sheet.neighbour(first.id, 1), second.id);
  assert.equal(sheet.neighbour(first.id, -1), null);
  assert.equal(sheet.neighbour(second.id, 1), null);
});

test("each change is announced once, and an edit to the same text is not", () => {
  const sheet = new Sheet();
  const seen = [];
  sheet.subscribe((change) => seen.push(change.type));
  const {id} = sheet.lines[0];
  sheet.edit(id, "a");
  sheet.edit(id, "a");
  sheet.toggle(id);
  sheet.add();
  sheet.select(id);
  sheet.select(id);
  sheet.remove(id);
  sheet.undo();
  assert.deepEqual(seen, ["edit", "toggle", "add", "select", "remove", "undo"]);
});

test("the antiderivative is hidden by itself, and a slope field keeps its ends", () => {
  const sheet = filled("\\int x\\,dx", "y'=x");
  const [first, second] = sheet.lines.map(({id}) => id);
  sheet.togglePrimitive(first);
  assert.deepEqual([sheet.lines[0].hidden, sheet.lines[0].hiddenPrimitive], [false, true]);
  const domain = {x: ["-2", "2pi"], y: ["", ""]};
  sheet.setDomain(second, domain);
  sheet.setDomain(second, structuredClone(domain));
  const again = new Sheet(JSON.parse(JSON.stringify(sheet)));
  assert.equal(again.lines[0].hiddenPrimitive, true);
  assert.deepEqual(again.lines[1].domain, domain);
  // One step back, and what is hidden stays hidden.
  sheet.undo();
  assert.equal(sheet.lines[1].domain, undefined);
  assert.equal(sheet.lines[0].hiddenPrimitive, true);
  assert.equal(sheet.canUndo, false);
  // Sheets from before had one switch for both; damaged ends are left out.
  const old = new Sheet({lines: [{latex: "a", hidden: true, domain: {x: [1, 2], y: ["", ""]}}]});
  assert.equal(old.lines[0].hiddenPrimitive, true);
  assert.equal(old.lines[0].domain, undefined);
});
test("reordering retains line identity, settings and selection in both directions", () => {
  const sheet = filled("a=2","y=ax","x");
  const first = sheet.lines[0].id;
  const selected = sheet.selected;
  sheet.setRange(first,[-5,5]);
  sheet.toggle(first);
  sheet.move(first,-1);
  sheet.move(first,0);
  assert.equal(sheet.canUndo,false);
  sheet.move(first,2);
  assert.equal(sheet.selected,selected);
  assert.deepEqual(texts(sheet),["y=ax","x","a=2"]);
  sheet.undo();
  assert.equal(sheet.lines[0].id,first);
  sheet.redo();
  assert.equal(sheet.lines[2].hidden,true);
  assert.deepEqual(sheet.lines[2].range,[-5,5]);
});

test("parked sheets retain separate undo and redo histories and distinct IDs", () => {
  const sheet = filled("x");
  const first = sheet.selected;
  sheet.edit(first,"x^2");
  sheet.undo();
  const a = sheet.park();
  sheet.switchTo({});
  assert.equal(sheet.canRedo,false);
  assert.notEqual(sheet.selected,first);
  sheet.edit(sheet.selected,"y=3");
  const b = sheet.park();
  sheet.switchTo({session:a});
  sheet.redo();
  assert.deepEqual(texts(sheet),["x^2"]);
  sheet.switchTo({session:b});
  sheet.undo();
  assert.deepEqual(texts(sheet),[""]);
});
