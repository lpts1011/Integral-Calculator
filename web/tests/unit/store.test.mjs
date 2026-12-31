import assert from "node:assert/strict";
import {test} from "node:test";
import {COLORS} from "../../canvas/js/colors.js";
import {Sheet} from "../../canvas/js/sheet.js";
import {Saver, load} from "../../canvas/js/store.js";

const memory = (start = {}) => {
  const kept = new Map(Object.entries(start));
  return {getItem: (key) => kept.get(key) ?? null, setItem: (key, text) => kept.set(key, text), kept};
};

test("a sheet comes back as it was", () => {
  const sheet = new Sheet();
  sheet.edit(sheet.lines[0].id, "a=2");
  sheet.setRange(sheet.lines[0].id, [0, 5]);
  sheet.add();
  sheet.edit(sheet.add().id, "y=ax");
  sheet.toggle(sheet.lines[2].id);
  sheet.select(sheet.lines[0].id);
  sheet.remove(sheet.lines[1].id);
  const storage = memory();
  const saver = new Saver(() => ({sheet, view: {x: 1, y: 2, scale: 30}}), undefined, () => storage);
  saver.later();
  saver.now();
  const saved = load(() => storage);
  assert.deepEqual(saved.view, {x: 1, y: 2, scale: 30});
  const again = new Sheet(saved.sheet);
  assert.deepEqual(again.toJSON(), {
    lines: [
      {latex: "a=2", color: COLORS[0], hidden: false, hiddenPrimitive: false, range: [0, 5], method: undefined, delta: undefined, engine: undefined, constants: undefined, domain: undefined},
      {latex: "y=ax", color: COLORS[2], hidden: true, hiddenPrimitive: false, range: undefined, method: undefined, delta: undefined, engine: undefined, constants: undefined, domain: undefined},
    ],
    selected: 0,
  });
  assert.equal(again.canUndo, false);
  assert.notEqual(again.add().id, again.lines[0].id);
});

test("damaged data gives what can still be read", () => {
  for (const text of ["", "{", "null", "[]", "7", '{"version":2}', '{"sheet":{}}']) {
    assert.equal(load(() => memory({"integral-studio:canvas": text})), null, text);
  }
  assert.equal(load(() => { throw new Error("switched off"); }), null);
  for (const saved of [null, {}, {lines: 5}, {lines: []}, {lines: [null, {latex: 3}], selected: 9}]) {
    assert.deepEqual(new Sheet(saved).lines.map(({latex}) => latex), [""]);
  }
  const sheet = new Sheet({
    lines: [{latex: "x", color: "red", range: [3, 1], hidden: "yes"}, 4], selected: "1"});
  assert.deepEqual(sheet.toJSON().lines, [
    {latex: "x", color: COLORS[0], hidden: false, hiddenPrimitive: false, range: undefined, method: undefined, delta: undefined, engine: undefined, constants: undefined, domain: undefined}]);
});

test("nothing is written without a change, and a failure is reported", () => {
  let written = 0;
  const results = [];
  const storage = {setItem: () => { written += 1; }};
  const saver = new Saver(() => ({}), (worked) => results.push(worked), () => storage);
  saver.now();
  assert.equal(written, 0);
  saver.later();
  saver.now();
  saver.now();
  assert.equal(written, 1);
  storage.setItem = () => { throw new Error("full"); };
  saver.later();
  saver.now();
  assert.deepEqual(results, [true, false]);
});

test("clear leaves one empty line, and can be undone", () => {
  const sheet = new Sheet();
  sheet.edit(sheet.lines[0].id, "a");
  sheet.edit(sheet.add().id, "b");
  sheet.remove(sheet.lines[0].id);
  sheet.clear();
  assert.equal(sheet.isEmpty, true);
  assert.equal(sheet.lines.length, 1);
  assert.equal(sheet.lines[0].color, COLORS[0]);
  sheet.undo();
  assert.equal(sheet.lines[0].latex, "b");
});
