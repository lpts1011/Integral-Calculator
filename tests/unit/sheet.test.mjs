import assert from "node:assert/strict";
import {test} from "node:test";
import {COLORS} from "../../web/js/colors.js";
import {Sheet} from "../../web/js/sheet.js";

const texts = (sheet) => sheet.lines.map((line) => line.latex);

function filled(...latex) {
  const sheet = new Sheet();
  sheet.edit(sheet.lines[0].id, latex[0]);
  for (const text of latex.slice(1)) sheet.edit(sheet.add().id, text);
  return sheet;
}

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
  assert.deepEqual(sheet.lines[0], {id, color, latex: "b", hidden: false});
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

test("undo keeps a line typed since the only line was removed", () => {
  const sheet = filled("a");
  sheet.remove(sheet.lines[0].id);
  sheet.edit(sheet.lines[0].id, "b");
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a", "b"]);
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

test("undo never throws away what was typed after a drag", () => {
  const sheet = filled("a=1", "b");
  sheet.drag(sheet.lines[0].id, "a=2");
  sheet.drop();
  sheet.edit(sheet.lines[0].id, "a=25");
  assert.equal(sheet.canUndo, false);
  // A line that was dragged and then removed comes back first, then its old text.
  sheet.drag(sheet.lines[0].id, "a=3");
  sheet.drop();
  sheet.remove(sheet.lines[0].id);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=3", "b"]);
  sheet.undo();
  assert.deepEqual(texts(sheet), ["a=25", "b"]);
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
  assert.deepEqual(seen, ["edit", "toggle", "add", "select", "remove", "restore"]);
});
