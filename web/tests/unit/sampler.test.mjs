import assert from "node:assert/strict";
import {test} from "node:test";
import {sample} from "../../canvas/js/sampler.js";
import {erf, erfc, gamma, pow, zeta} from "../../canvas/js/special.js";

// The starting view: 60 pixels per unit, and half a pixel between samples.
const VIEW = {from: -8, to: 8, step: 1 / 120, yScale: 60, low: -5, high: 5};
const pieces = (fn, view = {}) => sample(fn, {...VIEW, ...view});
const ends = (piece) => [piece[0], piece.at(-1)];
const near = (value, expected, room = 1e-6) =>
  assert.ok(Math.abs(value - expected) <= room, `${value} is not ${expected}`);

test("a smooth curve is one piece over the whole view", () => {
  for (const fn of [Math.sin, (x) => x ** 10, (x) => Math.exp(x), () => 2]) {
    const found = pieces(fn);
    assert.equal(found.length, 1);
    assert.ok(found[0][0][0] <= -8 && found[0].at(-1)[0] >= 8);
  }
});

test("tan x breaks at each pole and runs off the screen on both sides", () => {
  const found = pieces(Math.tan);
  assert.equal(found.length, 7);
  for (let i = 0; i + 1 < found.length; i += 1) {
    const pole = Math.PI * (i - 2.5);
    near(found[i].at(-1)[0], pole);
    near(found[i + 1][0][0], pole);
    assert.ok(found[i].at(-1)[1] > 1e3 && found[i + 1][0][1] < -1e3);
  }
});

test("1/x and 1/x^2 leave the screen at 0", () => {
  const odd = pieces((x) => 1 / x);
  assert.equal(odd.length, 2);
  assert.ok(odd[0].at(-1)[1] < -1e3 && odd[1][0][1] > 1e3);
  // Moved, so that no sample lands on the pole.
  for (const pole of [0, 0.3123, Math.SQRT2]) {
    const even = pieces((x) => 1 / (x - pole) ** 2);
    for (const piece of even) {
      for (const [x, y] of piece) assert.ok(Math.abs(x - pole) > 0.4 || y > 5);
    }
  }
});

test("floor(x) is flat steps with exact ends, at any zoom", () => {
  const found = pieces(Math.floor, {from: -2.5, to: 2.5});
  assert.deepEqual(found.map((piece) => piece[0][1]), [-3, -2, -1, 0, 1, 2]);
  for (const piece of found) assert.equal(new Set(piece.map((point) => point[1])).size, 1);
  near(found[2].at(-1)[0], 0);
  near(found[3][0][0], 0);
  // 6 pixels per unit: a step is still a break and not a slope.
  assert.equal(pieces(Math.floor, {from: -10.5, to: 10.5, step: 1 / 12, yScale: 6}).length, 22);
});

test("a curve starts exactly where it is defined", () => {
  const [root] = pieces(Math.sqrt);
  near(root[0][0], 0, 1e-9);
  near(root[0][1], 0, 1e-4);
  const [arc, ...rest] = pieces(Math.asin);
  assert.equal(rest.length, 0);
  const [start, end] = ends(arc);
  near(start[0], -1, 1e-9);
  near(start[1], -Math.PI / 2, 1e-6);
  near(end[0], 1, 1e-9);
  const [log] = pieces(Math.log);
  assert.ok(log[0][1] < -5);
});

test("a single missing point does not break the curve", () => {
  assert.equal(pieces((x) => Math.sin(x) / x).length, 1);
  assert.equal(pieces((x) => (x * x - 1) / (x - 1)).length, 1);
  // With different sides it does.
  assert.equal(pieces((x) => Math.abs(x) / x).length, 2);
});

test("a steep but continuous curve stays whole", () => {
  assert.equal(pieces((x) => Math.tanh(1e6 * x)).length, 1);
  assert.equal(pieces((x) => 1000 * x).length, 1);
  assert.equal(pieces(Math.cbrt).length, 1);
  assert.equal(pieces((x) => Math.atan(1e5 * (x - 0.123))).length, 1);
});

test("small jumps are found", () => {
  assert.equal(pieces((x) => (x < 0.7 ? 1 : 1.1)).length, 2);
  assert.equal(pieces((x) => Math.exp(1 / x) / (1 + Math.exp(1 / x))).length, 2);
});

test("points that stand alone are not drawn", () => {
  const found = pieces((x) => pow(x, x));
  assert.equal(found.length, 1);
  assert.ok(found[0][0][0] >= 0);
});

test("a function without values gives nothing", () => {
  assert.deepEqual(pieces(() => NaN), []);
  assert.deepEqual(pieces((x) => Math.sqrt(-1 - x * x)), []);
});

test("wild functions stay within the time of a frame", () => {
  for (const fn of [(x) => Math.sin(1 / x), (x) => Math.sin(1e4 * x), (x) => Math.tan(500 * x)]) {
    let calls = 0;
    sample((x) => { calls += 1; return fn(x); }, VIEW);
    assert.ok(calls < 80_000, `${calls} calls`);
  }
});

test("deep zoom keeps enough digits", () => {
  const view = {from: 1 - 1e-9, to: 1 + 1e-9, step: 1e-12, yScale: 5e11};
  const found = pieces((x) => x * x, view);
  assert.equal(found.length, 1);
});

test("special functions", () => {
  near(gamma(5), 24, 0);
  near(gamma(0.5), Math.sqrt(Math.PI), 1e-14);
  near(gamma(-1.5), 2.3632718012073548, 1e-13);
  near(gamma(171.5) / 9.483367566824795e307, 1, 1e-10);
  assert.ok(Number.isNaN(gamma(-2)));
  near(erf(0.5), 0.5204998778130465, 1e-15);
  near(erf(-3.5), -0.9999992569016276, 1e-15);
  near(erfc(5) / 1.5374597944280349e-12, 1, 1e-12);
  near(erf(3.0000001) - erf(3), 1.4e-11, 1e-12);
  near(zeta(2), Math.PI ** 2 / 6, 1e-14);
  near(zeta(0), -0.5, 1e-14);
  near(zeta(-1), -1 / 12, 1e-14);
  near(zeta(0.5), -1.4603545088095868, 1e-13);
  assert.equal(pow(-8, 1 / 3), -2);
  assert.ok(Number.isNaN(pow(-8, 0.5)));
  assert.ok(Number.isNaN(pow(-2, Math.PI)));
});
