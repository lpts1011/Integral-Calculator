import assert from "node:assert/strict";
import {test} from "node:test";
import {trace} from "../../canvas/js/implicit.js";
import {difference} from "../../canvas/js/special.js";

const SCALE = 60;
const VIEW = {from: -8, to: 8, low: -4, high: 4, scale: SCALE};
const pixels = (length) => length * SCALE;

// Pixels from a point to the nearest thing drawn.
function away({segments, dots}, x, y) {
  let best = Infinity;
  for (let i = 0; i < segments.length; i += 4) {
    const [ax, ay, bx, by] = segments.slice(i, i + 4);
    const [dx, dy] = [bx - ax, by - ay];
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
    best = Math.min(best, Math.hypot(x - ax - t * dx, y - ay - t * dy));
  }
  for (let i = 0; i < dots.length; i += 2) best = Math.min(best, Math.hypot(x - dots[i], y - dots[i + 1]));
  return pixels(best);
}

// Every point of the true curve is drawn, and nothing else is.
function check(F, curve, isOn, view = VIEW) {
  const drawn = trace(F, view);
  for (const [x, y] of curve) {
    const gap = away(drawn, x, y);
    assert.ok(gap < 1.2, `(${x}, ${y}) is ${gap.toFixed(2)} pixels from the curve`);
  }
  const middles = [];
  for (let i = 0; i < drawn.segments.length; i += 4) {
    const [ax, ay, bx, by] = drawn.segments.slice(i, i + 4);
    middles.push([(ax + bx) / 2, (ay + by) / 2]);
  }
  for (let i = 0; i < drawn.dots.length; i += 2) middles.push([drawn.dots[i], drawn.dots[i + 1]]);
  for (const [x, y] of middles) {
    assert.ok(isOn(x, y) < 0.5, `drawn at (${x}, ${y}), ${isOn(x, y).toFixed(2)} pixels off`);
  }
  return drawn;
}

const along = (count, fn) => Array.from({length: count}, (_, i) => fn(i / (count - 1)));
const circle = (r) => along(200, (t) => [r * Math.cos(2 * Math.PI * t), r * Math.sin(2 * Math.PI * t)]);
const offCircle = (r) => (x, y) => pixels(Math.abs(Math.hypot(x, y) - r));

test("circles, down to a few pixels", () => {
  for (const r of [3, 1, 0.1, 0.05]) check((x, y) => x * x + y * y - r * r, circle(r), offCircle(r));
});

test("straight lines, on and off the grid", () => {
  check((x) => x - 3, along(50, (t) => [3, -4 + 8 * t]), (x) => pixels(Math.abs(x - 3)));
  check((x, y) => x - y, along(50, (t) => [-4 + 8 * t, -4 + 8 * t]), (x, y) => pixels(Math.abs(x - y)));
});

test("branches that cross, and a cusp", () => {
  check((x, y) => x * y, along(99, (t) => [-8 + 16 * t, 0]).concat(along(99, (t) => [0, -4 + 8 * t])),
    (x, y) => pixels(Math.min(Math.abs(x), Math.abs(y))));
  const drawn = trace((x, y) => y * y - x ** 3, VIEW);
  for (const x of [0.05, 0.1, 0.5, 2]) assert.ok(away(drawn, x, x ** 1.5) < 1.2, `cusp at ${x}`);
  assert.ok(away(drawn, 0, 0) < 3);
});

test("poles and jumps are not curves", () => {
  assert.deepEqual(trace((x, y) => 1 / (x - y), VIEW).segments, []);
  assert.deepEqual(trace((x, y) => 1 / (x * x + y * y - 1), VIEW).segments, []);
  check((x, y) => y - Math.floor(x), along(97, (t) => {
    const x = -3.9 + 7.8 * t;
    return [x, Math.floor(x)];
  }), (x, y) => pixels(Math.abs(y - Math.round(y))));
  check((x, y) => y - Math.tan(x), along(60, (t) => [-1.3 + 2.6 * t, Math.tan(-1.3 + 2.6 * t)]),
    (x, y) => pixels(Math.abs(Math.atan(y) - Math.atan(Math.tan(x)))));
});

test("curves without a change of sign", () => {
  check((x, y) => (x - y) ** 2, along(50, (t) => [-3 + 6 * t, -3 + 6 * t]),
    (x, y) => pixels(Math.abs(x - y)));
  check((x, y) => (x * x + y * y - 4) ** 2, circle(2), offCircle(2));
  const {dots} = trace((x, y) => (x - 1) ** 2 + (y - 2) ** 2, VIEW);
  assert.ok(dots.length && Math.hypot(dots[0] - 1, dots[1] - 2) < 1e-3);
  // Close to zero is not zero.
  const none = trace((x, y) => (x - y) ** 2 + 1e-4, VIEW);
  assert.equal(none.segments.length + none.dots.length, 0);
});

test("a curve at the end of the domain", () => {
  check((x, y) => Math.sqrt(4 - x * x - y * y), circle(2), offCircle(2));
  check((x, y) => Math.sqrt(x) + Math.sqrt(y) - 2,
    along(60, (t) => [4 * t, (2 - Math.sqrt(4 * t)) ** 2]), () => 0);
});

test("an equation that holds on an area", () => {
  // Around (6, 2), where rounding is worse than around the origin.
  const {areas, segments, dots} = trace((x, y) =>
    difference(Math.abs(x + 6 - 6) + Math.abs(y + 2 - 2), Math.abs(x + y + 8 - 8)), VIEW);
  assert.equal(segments.length + dots.length, 0);
  let covered = 0;
  for (let i = 0; i < areas.length; i += 4) {
    const [x, y, wide, tall] = areas.slice(i, i + 4);
    const [mx, my] = [Math.abs(x) > Math.abs(x + wide) ? x : x + wide, y + tall / 2];
    assert.ok(mx * my > 0 || pixels(Math.min(Math.abs(mx), Math.abs(my))) < 1, `(${mx}, ${my})`);
    covered += wide * tall;
  }
  assert.ok(Math.abs(covered - 64) < 2, `${covered}`);
});

test("a quick trace still finds the curve", () => {
  const {segments} = trace((x, y) => x * x + y * y - 9, VIEW, true);
  for (const [x, y] of circle(3)) assert.ok(away({segments, dots: []}, x, y) < 1.2);
});

test("branches that cross in a dense pattern are joined, all over the view", () => {
  const F = (x, y) => Math.sin(4 * x) * Math.sin(4 * y);
  for (const quick of [false, true]) {
    const drawn = trace(F, VIEW, quick);
    for (const x of [-9, -1, 5]) {
      for (const y of [-4, 0, 4]) {
        const gap = away(drawn, (x * Math.PI) / 4, (y * Math.PI) / 4);
        assert.ok(gap < 0.5, `(${x}, ${y}): ${gap}`);
      }
    }
  }
});

test("far from the origin and far zoomed in", () => {
  for (const scale of [1e-3, 1e6]) {
    const r = 200 / scale;
    const half = 300 / scale;
    const view = {from: 5 * r - half, to: 5 * r + half, low: -half, high: half, scale};
    const {segments} = trace((x, y) => (x - 5 * r) ** 2 + y * y - r * r, view);
    assert.ok(segments.length > 400);
    for (let i = 0; i < segments.length; i += 2) {
      const off = Math.abs(Math.hypot(segments[i] - 5 * r, segments[i + 1]) - r) * scale;
      assert.ok(off < 0.1, `${off} pixels`);
    }
  }
});
