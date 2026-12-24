// The special points of a curve: zeros, turning points and where it meets others.
//
// A curve is {fn} for y = fn(x), or {equation, segments} for equation(x, y) = 0
// with the lines that implicit.js found. A window is what graph.js gives the
// sampler. Points are [x, y].
import {sample} from "./sampler.js";
import {difference} from "./special.js";

const MOST = 200;
const HALVINGS = 80;

function bisect(fn, a, fa, b) {
  for (let n = 0; n < HALVINGS; n += 1) {
    const x = (a + b) / 2;
    if (x === a || x === b) break;
    const f = fn(x);
    if (f === 0) return x;
    if ((f < 0) === (fa < 0)) a = x;
    else b = x;
  }
  return (a + b) / 2;
}

// Where fn is lowest between a and b.
function lowest(fn, a, b) {
  const ratio = (Math.sqrt(5) - 1) / 2;
  let [c, d] = [b - ratio * (b - a), a + ratio * (b - a)];
  let [fc, fd] = [fn(c), fn(d)];
  for (let n = 0; n < HALVINGS && c < d; n += 1) {
    if (fc < fd) {
      [b, d, fd] = [d, c, fc];
      c = b - ratio * (b - a);
      fc = fn(c);
    } else {
      [a, c, fc] = [c, d, fd];
      d = a + ratio * (b - a);
      fd = fn(d);
    }
  }
  return (a + b) / 2;
}

// The turning point of fn between a and b, where it is lowest (sign 1) or
// highest (-1). Near it fn is flat within rounding, so the middle between the two
// places where it leaves that height is far more exact than the lowest value.
function turn(fn, a, b, sign) {
  const x = lowest((t) => sign * fn(t), a, b);
  const y = fn(x);
  const room = 1e-12 * Math.max(Math.abs(fn(a) - y), Math.abs(fn(b) - y)) + 1e-15 * Math.abs(y);
  const leaves = (outside) => {
    let inside = x;
    for (let n = 0; n < HALVINGS; n += 1) {
      const middle = (inside + outside) / 2;
      if (middle === inside || middle === outside) break;
      if (Math.abs(fn(middle) - y) > room) outside = middle;
      else inside = middle;
    }
    return inside;
  };
  return (leaves(a) + leaves(b)) / 2;
}

// Calls found(i, k, sign) where the points i to k are lower (1) or higher (-1)
// than their neighbours. Rounding noise does not count, nor does a level stretch.
function eachTurn(piece, room, found) {
  let i = 1;
  while (i < piece.length - 1) {
    const y = piece[i][1];
    let k = i;
    while (k + 1 < piece.length && Math.abs(piece[k + 1][1] - y) <= room(y)) k += 1;
    if (k + 1 < piece.length) {
      const before = piece[i - 1][1] - y;
      const after = piece[k + 1][1] - y;
      const level = k > i + 1 && piece.slice(i, k + 1).every((point) => point[1] === y);
      if (Math.abs(before) > room(y) && (before > 0) === (after > 0) && !level) {
        found(i, k, before > 0 ? 1 : -1);
      }
    }
    i = k + 1;
  }
}

// The pieces of a curve without the points that a hole or an end has doubled.
const unbroken = (fn, window) => sample(fn, window).map((piece) =>
  piece.filter(([x], i) => !i || x - piece[i - 1][0] > window.step * 1e-6)).filter((piece) => piece.length > 1);

const noise = ({low, high}) => (y) => 4e-15 * Math.abs(y) + 1e-14 * (high - low);

export function zeros(fn, window) {
  const found = [];
  for (const piece of unbroken(fn, window)) {
    for (let i = 0; i + 1 < piece.length && found.length < MOST; i += 1) {
      const [[a, fa], [b, fb]] = [piece[i], piece[i + 1]];
      if (fa && fb && (fa < 0) !== (fb < 0)) found.push(bisect(fn, a, fa, b));
      // Exactly zero at one sample. More in a row are a level stretch.
      if (fb === 0 && fa && piece[i + 2]?.[1] !== 0) found.push(b);
    }
    // Zero without crossing, as x^2.
    eachTurn(piece, () => 0, (i, k, sign) => {
      const [from, to] = [piece[i - 1], piece[k + 1]];
      if ((sign > 0) !== (piece[i][1] > 0) || found.length >= MOST) return;
      const x = turn(fn, from[0], to[0], sign);
      const size = Math.max(Math.abs(from[1]), Math.abs(to[1]));
      if (Math.abs(fn(x)) <= 1e-9 * size) found.push(x);
    });
    // Zero where the function ends, as sqrt(x).
    for (const [end, next] of [[piece[0], piece[1]], [piece.at(-1), piece.at(-2)]]) {
      const inside = end[0] > window.from && end[0] < window.to;
      if (inside && next?.[1] && Math.abs(end[1]) <= 1e-6 * Math.abs(next[1])) found.push(end[0]);
    }
  }
  return found;
}

export function turns(fn, window) {
  const found = [];
  for (const piece of unbroken(fn, window)) {
    eachTurn(piece, noise(window), (i, k, sign) => {
      if (found.length < MOST) found.push(turn(fn, piece[i - 1][0], piece[k + 1][0], sign));
    });
  }
  return found;
}

// Points on F = 0 where G is zero as well, near the lines drawn for F.
function along(F, G, segments, {scale}) {
  const pixel = 1 / scale;
  const h = pixel * 1e-2;
  const found = [];
  const slope = (fn, x, y) => [
    (fn(x + h, y) - fn(x - h, y)) / (2 * h), (fn(x, y + h) - fn(x, y - h)) / (2 * h)];
  for (let i = 0; i < segments.length && found.length < MOST; i += 4) {
    const [ax, ay, bx, by] = segments.slice(i, i + 4);
    const [ga, gb] = [G(ax, ay), G(bx, by)];
    if (!(ga * gb < 0) && !(ga === 0 && gb !== 0)) continue;
    const t = ga / (ga - gb);
    let [x, y] = [ax + (bx - ax) * t, ay + (by - ay) * t];
    const start = [x, y];
    let step = Infinity;
    for (let n = 0; n < 20 && step > 1e-9 * pixel; n += 1) {
      const [f, g] = [F(x, y), G(x, y)];
      const [[fx, fy], [gx, gy]] = [slope(F, x, y), slope(G, x, y)];
      const base = fx * gy - fy * gx;
      const [dx, dy] = [(f * gy - g * fy) / base, (g * fx - f * gx) / base];
      x -= dx;
      y -= dy;
      step = Math.hypot(dx, dy);
      if (!(step < 50 * pixel)) break;
    }
    if (step < 1e-3 * pixel && Math.hypot(x - start[0], y - start[1]) < 6 * pixel) found.push([x, y]);
  }
  return found;
}

const slopes = (F, {scale}) => {
  const h = 1e-3 / scale;
  return {
    x: (x, y) => (F(x + h, y) - F(x - h, y)) / (2 * h),
    y: (x, y) => (F(x, y + h) - F(x, y - h)) / (2 * h),
  };
};

function meetings(a, b, window) {
  if (a.fn && b.fn) {
    const apart = (x) => difference(a.fn(x), b.fn(x));
    const level = {...window, low: window.low - window.high, high: window.high - window.low};
    return zeros(apart, level).map((x) => [x, a.fn(x)]);
  }
  if (a.fn) return zeros((x) => b.equation(x, a.fn(x)), window).map((x) => [x, a.fn(x)]);
  if (b.fn) return meetings(b, a, window);
  const crossed = along(a.equation, b.equation, a.segments, window);
  // Where they only touch, b has its lowest or highest value along a.
  const [f, g] = [slopes(a.equation, window), slopes(b.equation, window)];
  const turning = (x, y) => f.x(x, y) * g.y(x, y) - f.y(x, y) * g.x(x, y);
  const touched = along(a.equation, turning, a.segments, window).filter(([x, y]) => {
    const step = 2 / window.scale;
    const beside = Math.max(...[[step, 0], [-step, 0], [0, step], [0, -step]].map(
      ([dx, dy]) => Math.abs(b.equation(x + dx, y + dy))));
    return Math.abs(b.equation(x, y)) <= 1e-6 * beside;
  });
  return [...crossed, ...touched];
}

function own(curve, window) {
  if (curve.fn) {
    return [...zeros(curve.fn, window), ...turns(curve.fn, window)].map((x) => [x, curve.fn(x)]);
  }
  const F = curve.equation;
  const slope = slopes(F, window);
  const level = along(F, slope.x, curve.segments, window).filter(([x, y]) => {
    // Where branches cross, the curve has no top or bottom.
    const steep = Math.abs(slope.y(x, y));
    return steep > 1e-3 * Math.abs(slope.y(x, y + 20 / window.scale) - slope.y(x, y - 20 / window.scale));
  });
  return [...zeros((x) => F(x, 0), window).map((x) => [x, 0]), ...level];
}

// The special points of one curve in view, each once.
export function specialPoints(curve, others, window) {
  const {from, to, low, high, scale} = window;
  const kept = [];
  const all = [...own(curve, window), ...others.flatMap((other) => meetings(curve, other, window))];
  for (const [x, y] of all) {
    const inView = x >= from && x <= to && y >= low && y <= high;
    if (!inView) continue;
    if (kept.some(([a, b]) => Math.hypot(a - x, b - y) * scale < 0.5)) continue;
    kept.push([x, y]);
  }
  return kept;
}
