import assert from "node:assert/strict";
import {test} from "node:test";
import {niceStep, stepLabel} from "../../canvas/js/graph.js";

test("grid steps are 1, 2 or 5 times a power of ten", () => {
  assert.equal(niceStep(1 / 100, 100), 1);
  assert.equal(niceStep(1 / 60, 100), 2);
  assert.equal(niceStep(1 / 25, 100), 5);
  assert.equal(niceStep(1 / 12, 100), 10);
  assert.equal(Number(niceStep(1 / 5000, 100).toPrecision(6)), 0.02);
  assert.equal(niceStep(300, 100), 50000);
});

test("labels are short and have no rounding noise", () => {
  assert.equal(stepLabel(0.1 + 0.2, 0.1), "0.3");
  assert.equal(stepLabel(-2, 1), "−2");
  assert.equal(stepLabel(-0.0000001, 1), "0");
  assert.equal(stepLabel(-0.0001, 0.01), "0");
  assert.equal(stepLabel(0.006, 0.01), "0.01");
  assert.equal(stepLabel(2000000, 1000000), "2×10⁶");
  assert.equal(stepLabel(-0.00003, 0.00001), "−3×10⁻⁵");
});
