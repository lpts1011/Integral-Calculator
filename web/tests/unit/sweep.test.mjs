import assert from "node:assert/strict";
import {test} from "node:test";
import {answerParts} from "../../canvas/js/answers.js";
import {areaAt, sweepData} from "../../canvas/js/sweep.js";

const near = (value, wanted) => assert.ok(Math.abs(value - wanted) < 1e-6, `${value}`);

test("the area adds up from the lower limit, in either direction", () => {
  const data = sweepData(Math.sin, 0, 2 * Math.PI);
  near(areaAt(data, Math.PI), 2);
  near(areaAt(data, 1.2345), 1 - Math.cos(1.2345));
  near(areaAt(data, 2 * Math.PI), 0);
  const back = sweepData((x) => x, 2, 0);
  near(areaAt(back, 1), -1.5);
  near(areaAt(back, 0), -2);
  near(areaAt(sweepData((x) => Math.max(0, x), -1, 1), 1), 0.5);
});

test("there is no animation without a reliable area", () => {
  assert.equal(sweepData((x) => 1 / x, -1, 1), null);
  assert.equal(sweepData((x) => x, 0, Infinity), null);
  assert.equal(sweepData((x) => x, 1, 1), null);
});

test("what FriCAS says, and numbers with a power of ten", () => {
  const result = {model: {exact: {text_key: "not_available"}, result: {latex: "\\approx 1.5e-13 \\quad (\\pm 2)"}}};
  const labels = {fricas_differs: "different:", fricas_note: "from FriCAS"};
  const texts = (fricas) => answerParts({status: "done", result, fricas}, labels).map(({latex, text}) => latex ?? text);
  assert.deepEqual(texts({state: "found", fills: true, latex: "\\pi"}),
    ["=\\pi", "\\approx 1.5 \\cdot 10^{-13}", "(\\pm 2)", "from FriCAS"]);
  assert.deepEqual(texts({state: "differs", latex: "2"}).slice(-2), ["different:", "2"]);
});
