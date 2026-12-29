import {contourPass} from "./numerics.js";

// The points where F(x, y) = 0, for an equation in x and y.
//
// F is worked out on a grid of CELL pixels. Cells that the curve may cross are
// divided, down to one pixel, and the crossings on their sides are then found by
// root finding, so the lines lie on the curve itself. A change of sign at a pole
// or a jump is not a crossing: there F does not come near zero.
const CELL = 4;
// How often a cell is halved, by the number of cells that the curve may cross.
// A dense pattern has less detail to show, and must not take long either.
const depthFor = (cells) => (cells < 12_000 ? 2 : cells < 20_000 ? 1 : 0);
// Off the round numbers, or x = 3 would run exactly through the corners.
const SHIFT = {x: 0.1371, y: 0.2913};

const known = Number.isFinite;

// {segments: [x1, y1, x2, y2, ...], dots: [x, y, ...], areas: [x, y, width, height, ...]}
// With `quick` cells are not divided, for frames that must not take long.
export function trace(F, view, quick = false) {
  const found = contourPass(F, view, quick) ?? pass(F, view, quick);
  if (!found.areas.length) return found;
  // F is zero on an area. Beside it, rounding leaves tiny numbers of either sign,
  // which are no curve, so this time anything as small as that counts as zero.
  const {from, to, low, high} = view;
  const sizes = [];
  for (let i = 0; i < 400; i += 1) {
    const x = from + (to - from) * ((i % 20) + .5) / 20;
    const size = Math.abs(F(x, low + (high - low) * (Math.floor(i / 20) + .5) / 20));
    if (size > 0 && known(size)) sizes.push(size);
  }
  const usual = sizes.sort((a, b) => a - b)[sizes.length >> 1] ?? 0;
  return contourPass(F, view, quick, 1e-13 * usual) ?? pass((x, y) => {
    const f = F(x, y);
    return Math.abs(f) <= 1e-13 * usual ? 0 : f;
  }, view, quick);
}

function pass(F, {from, to, low, high, scale}, quick) {
  const segments = [];
  const dots = [];
  const areas = [];
  const size = CELL / scale;
  let calls = 0;
  let deepest = 0;
  // Neighbours in a row become one rectangle.
  const cover = (x, y, s) => {
    const n = areas.length - 4;
    const joins = n >= 0 && areas[n + 1] === y && areas[n + 3] === s
      && Math.abs(areas[n] + areas[n + 2] - x) < 1e-6 * s;
    if (joins) areas[n + 2] = x + s - areas[n];
    else areas.push(x, y, s, s);
  };
  const at = (x, y) => {
    calls += 1;
    return F(x, y);
  };

  // Where F is zero between two corners of opposite sign: [x, y], or null.
  const crossing = (ax, ay, fa, bx, by, fb) => {
    // On a nearly straight stretch this is a hundredth of a pixel, or a fifth.
    const small = (quick ? 0.05 : 2e-3) * (Math.abs(fa) + Math.abs(fb));
    const start = Math.min(Math.abs(fa), Math.abs(fb));
    let [low, high, below, above] = [0, 1, fa, fb];
    for (let n = 0; n < 40; n += 1) {
      // The straight line between the ends, or the middle when that gets stuck.
      const t = n % 3 === 2 ? (low + high) / 2 : low + (high - low) * (below / (below - above));
      const x = ax + (bx - ax) * t;
      const y = ay + (by - ay) * t;
      const f = at(x, y);
      if (Math.abs(f) <= small) return [x, y];
      if (!known(f) || (n === 14 && Math.abs(f) > start / 2)) return null;
      if ((f < 0) === (below < 0)) [low, below] = [t, f];
      else [high, above] = [t, f];
    }
    return null;
  };

  // The same between a corner with a value and one without: up to where F ends.
  // It may also be zero just there, as sqrt(1 - x^2 - y^2) is on the circle.
  const ending = (ax, ay, fa, bx, by) => {
    let [inside, outside, value] = [0, 1, fa];
    for (let n = 0; n < 50; n += 1) {
      const t = (inside + outside) / 2;
      const f = at(ax + (bx - ax) * t, ay + (by - ay) * t);
      if (known(f)) [inside, value] = [t, f];
      else outside = t;
      if ((value < 0) !== (fa < 0)) {
        return crossing(ax, ay, fa, ax + (bx - ax) * inside, ay + (by - ay) * inside, value);
      }
      if (n === 12 && Math.abs(value) > Math.abs(fa) / 4) return null;
    }
    return Math.abs(value) <= 1e-6 * Math.abs(fa)
      ? [ax + (bx - ax) * inside, ay + (by - ay) * inside] : null;
  };

  // Corners in order round the cell: (x, y), (x + s, y), (x + s, y + s), (x, y + s).
  const cell = (x, y, s, f, depth) => {
    const [a, b, c, d] = f;
    const values = f.filter(known);
    if (!values.length) return false;
    const whole = values.length === 4;
    const zeros = values.filter((value) => value === 0).length;
    if (zeros === 4) {
      cover(x, y, s);
      return true;
    }
    const negative = values.filter((value) => value < 0).length;
    const mixed = negative > 0 && negative < values.length;
    const least = Math.min(...values.map(Math.abs));
    const spread = Math.max(...values) - Math.min(...values);
    // As far as one can tell from the corners, zero is out of reach.
    if (whole && !mixed && least > spread) return false;

    const split = depth < deepest;
    if (split) {
      const centre = at(x + s / 2, y + s / 2);
      // How far F is from a level or tilted plane here.
      const bend = Math.abs(centre - (a + b + c + d) / 4);
      if (whole && !mixed && zeros === 0 && least > 2 * bend) return false;
      const saddle = (a < 0) === (c < 0) && (b < 0) === (d < 0);
      const straight = whole && mixed && zeros < 2 && bend < 0.05 * spread && !saddle;
      if (straight && emit(x, y, s, f)) return true;
      const h = s / 2;
      const south = at(x + h, y);
      const east = at(x + s, y + h);
      const north = at(x + h, y + s);
      const west = at(x, y + h);
      const found = [
        cell(x, y, h, [a, south, centre, west], depth + 1),
        cell(x + h, y, h, [south, b, east, centre], depth + 1),
        cell(x + h, y + h, h, [centre, east, c, north], depth + 1),
        cell(x, y + h, h, [west, centre, north, d], depth + 1),
      ];
      return found.includes(true);
    }
    if (zeros >= 2 && whole) {
      cover(x, y, s);
      return true;
    }
    return emit(x, y, s, f);
  };

  // The point near (x, y) where F is level, F there, and how much F changes
  // within h of it: [x, y, value, change].
  const levelPoint = (x, y, h) => {
    const f = at(x, y);
    const [e, w, n, s] = [at(x + h, y), at(x - h, y), at(x, y + h), at(x, y - h)];
    const twist = (at(x + h, y + h) - at(x - h, y + h) - at(x + h, y - h) + at(x - h, y - h)) / 4;
    const [gx, gy, xx, yy] = [(e - w) / 2, (n - s) / 2, e + w - 2 * f, n + s - 2 * f];
    const base = xx * yy - twist * twist;
    const [dx, dy] = [(twist * gy - yy * gx) / base, (twist * gx - xx * gy) / base];
    const room = Math.sqrt(Math.abs(base));
    if (!(Math.abs(dx) <= 1.5 && Math.abs(dy) <= 1.5)) return [x, y, f, 0];
    return [x + dx * h, y + dy * h, at(x + dx * h, y + dy * h), room];
  };

  // Joins the crossings on the sides of a cell. False when there is nothing to join.
  const emit = (x, y, s, f) => {
    const corners = [[x, y], [x + s, y], [x + s, y + s], [x, y + s]];
    const points = [];
    f.forEach((value, i) => {
      const next = f[(i + 1) % 4];
      const [p, q] = [corners[i], corners[(i + 1) % 4]];
      let point = null;
      if (known(value) && known(next)) {
        if ((value < 0) !== (next < 0)) point = crossing(...p, value, ...q, next);
      } else if (known(value)) point = ending(...p, value, ...q);
      else if (known(next)) point = ending(...q, next, ...p);
      if (point) points.push(point);
    });
    if (points.length === 2) segments.push(...points[0], ...points[1]);
    else if (points.length === 4) {
      // Two branches. Where F is level between them it is zero if they cross;
      // otherwise its sign there says which corners belong together.
      const [px, py, value, room] = levelPoint(x + s / 2, y + s / 2, s / 2);
      if (Math.abs(value) < 0.02 * room) {
        for (const point of points) segments.push(...point, px, py);
      } else {
        const pairs = (value < 0) === (f[0] < 0) ? [[0, 1], [2, 3]] : [[3, 0], [1, 2]];
        for (const [i, k] of pairs) segments.push(...points[i], ...points[k]);
      }
    }
    return points.length === 2 || points.length === 4;
  };

  // A curve that F touches without a change of sign, as (x - y)^2 = 0.
  const touch = (x, y) => {
    const near = (px, py) => Math.abs(px - x - size / 2) <= size && Math.abs(py - y - size / 2) <= size;
    const h = size * 1e-3;
    const fall = (px, py) => {
      const start = Math.abs(at(px, py));
      let value = start;
      for (let n = 0; n < 12; n += 1) {
        if (value <= 1e-9 * start) return [px, py];
        const gx = (at(px + h, py) - at(px - h, py)) / (2 * h);
        const gy = (at(px, py + h) - at(px, py - h)) / (2 * h);
        const f = at(px, py);
        const steep = gx * gx + gy * gy;
        px -= (2 * f * gx) / steep;
        py -= (2 * f * gy) / steep;
        const next = Math.abs(at(px, py));
        if (!near(px, py) || !(next < value / 2)) return null;
        value = next;
      }
      return null;
    };
    if (!fall(x + size / 2, y + size / 2)) return;
    for (let i = 0; i < 16; i += 1) {
      const point = fall(x + ((i % 4) + .5) * size / 4, y + (Math.floor(i / 4) + .5) * size / 4);
      if (point) dots.push(...point);
    }
  };

  const left = Math.floor(from / size - SHIFT.x);
  const bottom = Math.floor(low / size - SHIFT.y);
  const across = Math.ceil((to - from) / size) + 2;
  const up = Math.ceil((high - low) / size) + 2;
  const xAt = (i) => (left + i + SHIFT.x) * size;
  const yAt = (j) => (bottom + j + SHIFT.y) * size;
  const values = new Float64Array((across + 1) * (up + 1));
  for (let j = 0, n = 0; j <= up; j += 1) {
    const y = yAt(j);
    for (let i = 0; i <= across; i += 1, n += 1) values[n] = at(xAt(i), y);
  }
  // Most cells are far from the curve; this is the same test as in cell().
  const near = [];
  for (let j = 0; j < up; j += 1) {
    for (let i = 0; i < across; i += 1) {
      const n = j * (across + 1) + i;
      const [a, b, c, d] = [values[n], values[n + 1], values[n + across + 2], values[n + across + 1]];
      const least = Math.min(Math.abs(a), Math.abs(b), Math.abs(c), Math.abs(d));
      const spread = Math.max(a, b, c, d) - Math.min(a, b, c, d);
      if (!(least > spread && known(spread))) near.push([xAt(i), yAt(j), [a, b, c, d], known(spread)]);
    }
  }
  const empty = ([, , f]) => f.every((value) => value === 0 || Number.isNaN(value));
  deepest = quick ? 0 : depthFor(near.filter((item) => !empty(item)).length);
  for (const [x, y, f, whole] of near) {
    const found = cell(x, y, size, f, 0);
    if (!found && !quick && whole) touch(x, y);
  }
  return {segments, dots, areas, calls};
}
