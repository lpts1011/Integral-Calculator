import assert from "node:assert/strict";
import {test} from "node:test";
import {trace} from "../../canvas/js/implicit.js";
import {specialPoints, turns, zeros} from "../../canvas/js/points.js";

const WINDOW = {
  from: -8, to: 8, low: -4, high: 4, scale: 60, step: 1 / 120, yScale: 60,
};
const near = (found, expected) => {
  const round = (value) => Math.round(value * 1e6);
  const sorted = [...found].sort((a, b) =>
    round(a[0] ?? a) - round(b[0] ?? b) || a[1] - b[1]);
  assert.equal(sorted.length, expected.length, JSON.stringify(sorted));
  sorted.forEach((item, i) => [item].flat().forEach((value, k) =>
    assert.ok(Math.abs(value - [expected[i]].flat()[k]) < 1e-7, `${JSON.stringify(sorted)}`)));
};
const equation = (F) => ({equation: F, segments: trace(F, WINDOW).segments});

test("zeros that cross, touch, or stand at an end", () => {
  near(zeros((x) => x * x - 2, WINDOW), [-Math.SQRT2, Math.SQRT2]);
  near(zeros((x) => x * x, WINDOW), [0]);
  near(zeros((x) => (x - 1.23) ** 2 * (x + 2), WINDOW), [-2, 1.23]);
  near(zeros((x) => Math.abs(x - 0.7), WINDOW), [0.7]);
  near(zeros((x) => 1 + Math.cos(x), WINDOW), [-Math.PI, Math.PI]);
  near(zeros((x) => Math.sqrt(x - 1), WINDOW), [1]);
  near(zeros((x) => Math.log(x), WINDOW), [1]);
  near(zeros((x) => x ** 9, WINDOW), [0]);
});

test("no zeros at poles and jumps, on level stretches or close to the axis", () => {
  near(zeros((x) => 1 / x, WINDOW), []);
  near(zeros((x) => Math.floor(x) + 0.5, WINDOW), []);
  near(zeros(() => 0, WINDOW), []);
  near(zeros((x) => Math.max(x, 0), WINDOW), []);
  near(zeros((x) => x * x + 1e-9, WINDOW), []);
  near(zeros((x) => Math.exp(-x * x), WINDOW), []);
});

test("turning points", () => {
  near(turns(Math.sin, WINDOW), [-2.5, -1.5, -0.5, 0.5, 1.5, 2.5].map((n) => n * Math.PI));
  near(turns((x) => x ** 3 - 3 * x, WINDOW), [-1, 1]);
  near(turns((x) => Math.abs(x + 0.3), WINDOW), [-0.3]);
  near(turns((x) => x ** 10, WINDOW), [0]);
  near(turns((x) => (x - 1.1) ** 4 + 3, WINDOW), [1.1]);
  near(turns((x) => x * Math.exp(-x), WINDOW), [1]);
});

test("no turning points in rounding noise, level stretches and jumps", () => {
  near(turns((x) => Math.sin(x) ** 2 + Math.cos(x) ** 2, WINDOW), []);
  near(turns((x) => Math.max(x * x, 1), WINDOW), []);
  near(turns(Math.floor, WINDOW), []);
  near(turns((x) => x ** 3, WINDOW), []);
  near(turns((x) => (x * x - 1) / (x - 1), WINDOW), []);
});

test("where functions meet", () => {
  const points = specialPoints({fn: (x) => x * x + 1}, [{fn: (x) => x + 3}, {fn: (x) => 2 * x}], WINDOW);
  near(points, [[-1, 2], [0, 1], [1, 2]]);
  // The same curve twice has no single meeting point.
  near(specialPoints({fn: (x) => x + 9}, [{fn: (x) => x + 9}], WINDOW), []);
});

test("circles: zeros, top and bottom, and meetings", () => {
  const circle = equation((x, y) => x * x + y * y - 4);
  near(specialPoints(circle, [], WINDOW), [[-2, 0], [0, -2], [0, 2], [2, 0]]);
  const line = {fn: (x) => x};
  const r = Math.SQRT2;
  near(specialPoints(line, [circle], WINDOW), [[-r, -r], [0, 0], [r, r]]);
  near(specialPoints(circle, [line], WINDOW), [[-2, 0], [-r, -r], [0, -2], [0, 2], [r, r], [2, 0]]);
  const other = equation((x, y) => (x - 2) ** 2 + y * y - 4);
  const h = Math.sqrt(3);
  near(specialPoints(circle, [other], WINDOW),
    [[-2, 0], [0, -2], [0, 2], [1, -h], [1, h], [2, 0]]);
});

test("curves that only touch", () => {
  const circle = equation((x, y) => x * x + y * y - 4);
  const r = Math.SQRT2;
  near(specialPoints({fn: (x) => 2 * r - x}, [circle], WINDOW), [[r, r], [2 * r, 0]]);
  const other = equation((x, y) => (x - 3 * Math.cos(1)) ** 2 + (y - 3 * Math.sin(1)) ** 2 - 1);
  near(specialPoints(circle, [other], WINDOW),
    [[-2, 0], [0, -2], [0, 2], [2 * Math.cos(1), 2 * Math.sin(1)], [2, 0]]);
});

test("a cubic, and branches that cross", () => {
  const top = Math.sqrt(2 / (3 * Math.sqrt(3)));
  const x = -1 / Math.sqrt(3);
  near(specialPoints(equation((a, b) => b * b - a ** 3 + a), [], WINDOW),
    [[-1, 0], [x, -top], [x, top], [0, 0], [1, 0]]);
  near(specialPoints(equation((a, b) => a * b), [], WINDOW), []);
});
