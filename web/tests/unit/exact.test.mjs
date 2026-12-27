import assert from "node:assert/strict";
import {test} from "node:test";
import {ExactPoints, exactText} from "../../canvas/js/exact.js";

const two = [["√2", Math.SQRT2, false], ["2", 2, true]];
const parabola = {sides: ["x^2"]};
const line = {sides: ["2"]};
const settled = () => new Promise((resolve) => { setTimeout(resolve); });

test("exact text only where the numbers are rounded", () => {
  assert.equal(exactText(two, "1.4142", "2"), "(√2, 2)");
  assert.equal(exactText([["1/2", 0.5, true], ["−3", -3, true]], "0.5", "−3"), "");
  assert.equal(exactText([["1/3", 1 / 3, true], ["0", 0, true]], "0.333", "0"), "(1/3, 0)");
  assert.equal(exactText(null, "1", "2"), "");
});

test("each point is asked about once, and unfinished ones again", async () => {
  const asked = [];
  let found = 0;
  const answers = [[two, "later"], [null]];
  const exact = new ExactPoints(async (curve, others, points) => {
    asked.push(points);
    return answers.shift();
  }, () => { found += 1; });
  const look = () => exact.look(parabola, [line, {sides: null}], [[Math.SQRT2, 2], [0.7, 0.5]], 60);
  assert.deepEqual(look(), [null, null]);
  look();
  assert.equal(asked.length, 1);
  await settled();
  assert.deepEqual(look(), [two, null]);
  await settled();
  assert.deepEqual(look(), [two, null]);
  assert.deepEqual(asked, [[[Math.SQRT2, 2], [0.7, 0.5]], [[0.7, 0.5]]]);
  assert.equal(found, 2);
});

test("nothing is asked about a curve that is being dragged", () => {
  const exact = new ExactPoints(() => assert.fail(), () => {});
  assert.deepEqual(exact.look({sides: null}, [line], [[1, 2]], 60), [null]);
});
