// The number shown while something is dragged: an integral worked out by the
// page itself. It is null when its own error estimate is not small, so a
// divergent integral never shows a number.

// Gauss's rule with 7 points inside Kronrod's with 15: [point, Kronrod, Gauss].
const RULE = [
  [0.991455371120812639206854697526329, 0.022935322010529224963732008058970, 0],
  [0.949107912342758524526189684047851, 0.063092092629978553290700663189204, 0.129484966168869693270611432679082],
  [0.864864423359769072789712788640926, 0.104790010322250183839876322541518, 0],
  [0.741531185599394439863864773280788, 0.140653259715525918745189590510238, 0.279705391489276667901467771423780],
  [0.586087235467691130294144691258730, 0.169004726639267902826583426598550, 0],
  [0.405845151377397166906606412076961, 0.190350578064785409913256402421014, 0.381830050505118944950369775488975],
  [0.207784955007898467600689403773245, 0.204432940075298892414161999234649, 0],
];
const MIDDLE = [0.209482141084727828012999174891714, 0.417959183673469387755102040816327];

const PRECISION = 1e-7;
// About two milliseconds for an ordinary function.
const MOST_PIECES = 400;
// Uneven, so that no symmetry hides a pole or a narrow peak.
const FIRST_CUTS = [0, 0.137, 0.291, 0.458, 0.613, 0.779, 0.906, 1];
// The cuts of a second look, which must agree: the first may miss narrow peaks.
const SECOND_CUTS = Array.from({length: 48}, (_, i) => i / 47);
const AGREEMENT = 1e-5;

function estimate(fn, from, to) {
  const centre = (from + to) / 2;
  const half = (to - from) / 2;
  const middle = fn(centre);
  let fine = MIDDLE[0] * middle;
  let coarse = MIDDLE[1] * middle;
  let size = MIDDLE[0] * Math.abs(middle);
  for (const [point, kronrod, gauss] of RULE) {
    const left = fn(centre - half * point);
    const right = fn(centre + half * point);
    fine += kronrod * (left + right);
    coarse += gauss * (left + right);
    size += kronrod * (Math.abs(left) + Math.abs(right));
  }
  const value = fine * half;
  const error = Math.abs(fine - coarse) * half;
  // A pole at the very middle is no reason to stop: halving moves away from it.
  if (!Number.isFinite(size * half)) return {from, to, value: 0, error: Infinity, size: 0};
  return {from, to, value, error, size: size * half};
}

function finite(fn, from, to) {
  const first = adaptive(fn, from, to, FIRST_CUTS);
  const second = first && adaptive(fn, from, to, SECOND_CUTS);
  if (!second) return null;
  const {value, size} = second;
  // Zero wherever it was looked at: perhaps a peak in between.
  if (!size) return null;
  if (Math.abs(first.value - value) > AGREEMENT * Math.max(Math.abs(value), 1e-3 * size)) return null;
  // What is left when everything cancels is rounding.
  return Math.abs(value) <= 1e-14 * size ? 0 : value;
}

// {value, size}, where size is the integral of |fn|, or null when it does not settle.
function adaptive(fn, from, to, cuts) {
  const width = to - from;
  const pieces = cuts.slice(1).map((cut, i) =>
    estimate(fn, from + width * cuts[i], from + width * cut));
  while (pieces.length < MOST_PIECES) {
    let value = 0;
    let error = 0;
    let size = 0;
    let worst = 0;
    pieces.forEach((piece, i) => {
      value += piece.value;
      error += piece.error;
      size += piece.size;
      if (piece.error > pieces[worst].error) worst = i;
    });
    if (error <= PRECISION * Math.max(Math.abs(value), 1e-3 * size)) return {value, size};
    const {from: a, to: b} = pieces[worst];
    const cut = (a + b) / 2;
    if (cut === a || cut === b) return null;
    pieces.splice(worst, 1, estimate(fn, a, cut), estimate(fn, cut, b));
  }
  return null;
}

// The integral of fn between two limits, which may be infinite, or null.
export function integrate(fn, from, to) {
  if (Number.isNaN(from) || Number.isNaN(to)) return null;
  if (from === to) return Number.isFinite(from) ? 0 : null;
  if (from > to) {
    const turned = integrate(fn, to, from);
    return turned === null ? null : -turned;
  }
  if (Number.isFinite(from) && Number.isFinite(to)) return finite(fn, from, to);
  if (Number.isFinite(from)) {
    return finite((t) => fn(from + t / (1 - t)) / (1 - t) ** 2, 0, 1);
  }
  if (Number.isFinite(to)) return finite((t) => fn(to - t / (1 - t)) / (1 - t) ** 2, 0, 1);
  const left = integrate(fn, from, 0);
  const right = left === null ? null : integrate(fn, 0, to);
  return right === null ? null : left + right;
}
