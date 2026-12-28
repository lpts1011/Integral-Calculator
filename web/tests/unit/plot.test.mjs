import assert from "node:assert/strict";
import {test} from "node:test";
import "../../plot-tools.js";

const {snap, areaAt} = globalThis.plotTools;

test("dragged values snap to integers, quarter turns and opposite bounds", () => {
  assert.equal(snap(1.992, 3).text, "2");
  assert.equal(snap(1.571, 1.2 * Math.PI).text, "pi/2");
  assert.equal(snap(-2.354, 4).text, "-3*pi/4");
  assert.equal(snap(Math.PI * 2, 4).text, "2*pi");
  assert.equal(snap(1.415, 4, -Math.sqrt(2)).mirror, true);
  assert.equal(snap(1.58, 0.1).text, "1.58");
  assert.equal(snap(100.543, 1).value, 100.543);
});

test("nonuniform running totals work in both directions and stop at the endpoints", () => {
  assert.equal(areaAt({positions:[0,0.25,1],sums:[0,1,2]},0.25), 1);
  const reverse = {positions:[1,0.25,0],sums:[0,-1,-2]};
  assert.equal(areaAt(reverse,0.25), -1);
  assert.equal(areaAt(reverse,0.125), -1.5);
  assert.equal(areaAt(reverse,-2), -2);
});
