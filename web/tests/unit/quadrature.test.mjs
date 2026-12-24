import assert from "node:assert/strict";
import {test} from "node:test";
import {integrate} from "../../canvas/js/quadrature.js";

const near = (value, expected) => assert.ok(
  value !== null && Math.abs(value - expected) <= 1e-6 * Math.max(1, Math.abs(expected)),
  `${value} is not ${expected}`);

test("ordinary, singular and infinite integrals", () => {
  near(integrate((x) => x * x, 0, 1), 1 / 3);
  near(integrate((x) => x * x, 1, 0), -1 / 3);
  near(integrate(Math.sin, 0, 2 * Math.PI), 0);
  near(integrate((x) => 1 / Math.sqrt(x), 0, 1), 2);
  near(integrate(Math.log, 0, 1), -1);
  near(integrate((x) => Math.exp(-x), 0, Infinity), 1);
  near(integrate((x) => Math.exp(-x * x), -Infinity, Infinity), Math.sqrt(Math.PI));
  near(integrate((x) => 1 / (1 + x * x), -Infinity, 0), Math.PI / 2);
  near(integrate(Math.floor, 0.5, 3.25), 0 + 1 + 2 + 0.75);
  near(integrate((x) => Math.sin(40 * x) ** 2, 0, Math.PI), Math.PI / 2);
  near(integrate((x) => Math.exp(-((x - 3) ** 2) * 1e4), 0, 10), Math.sqrt(Math.PI) / 100);
  assert.equal(integrate((x) => x, 2, 2), 0);
});

test("a divergent integral has no number", () => {
  const over = (x) => 1 / x;
  for (const [fn, from, to] of [
    [over, 0, 1], [over, -1, 1], [over, -1.3, 0.9], [over, -2, 2], [over, 1, Infinity],
    [(x) => x ** -3, -1, 1],
    [(x) => 1 / (x - 0.1), -0.9, 1.1],
    [Math.tan, 0, Math.PI],
    [(x) => 1 / (x * Math.log(x)), 2, Infinity],
    [(x) => x, 0, Infinity],
    [(x) => x, -Infinity, Infinity],
  ]) assert.equal(integrate(fn, from, to), null, `${fn} from ${from} to ${to}`);
});

test("a peak too narrow to be sure of gives no number", () => {
  assert.equal(integrate((x) => Math.exp(-((x - 2024) ** 2) / 4), -Infinity, Infinity), null);
  assert.equal(integrate((x) => Math.cosh(x + Math.tan(x)) ** -2, 0, Infinity), null);
  assert.equal(integrate(() => 0, 0, 1), null);
});

test("what cancels is zero", () => {
  assert.equal(integrate((x) => 1e9 * Math.sin(x), -1, 1), 0);
});

test("where the function has no value, there is no number", () => {
  assert.equal(integrate(Math.log, -1, 1), null);
  assert.equal(integrate(Math.sqrt, NaN, 1), null);
});
