// Points along y = fn(x), in unbroken pieces.
//
// Neighbouring samples are half a pixel apart. Where they differ by more than
// NEAR pixels, the interval is halved towards the larger difference: on a steep
// curve the difference shrinks, at a jump or a pole it stays. So a line is
// never drawn across a jump, and every end is where the function really ends.
const NEAR = 1.5;
const HALVINGS = 60;
// Enough for any ordinary curve. A wilder one is drawn from its samples alone.
const MOST_CALLS = 60_000;

export function sample(fn, {from, to, step, yScale, low, high}) {
  let calls = 0;
  const at = (x) => {
    calls += 1;
    const y = fn(x);
    return [x, Number.isFinite(y) ? y : NaN];
  };
  const defined = (point) => !Number.isNaN(point[1]);
  const apart = (a, b) => Math.abs(a[1] - b[1]) * yScale > NEAR;
  const margin = high - low;
  // Both ends far above, or both far below: whatever is between cannot be seen.
  const unseen = (a, b) =>
    (a[1] > high + margin && b[1] > high + margin) || (a[1] < low - margin && b[1] < low - margin);

  // The last defined point between a defined and an undefined one.
  const edge = (inside, outside) => {
    for (let n = 0; n < HALVINGS; n += 1) {
      const x = (inside[0] + outside[0]) / 2;
      if (x === inside[0] || x === outside[0]) break;
      const middle = at(x);
      if (defined(middle)) inside = middle;
      else outside = middle;
    }
    return inside;
  };

  // null when a and b belong together; otherwise the points beside the gap.
  const gap = (a, b) => {
    if (!apart(a, b) || unseen(a, b) || calls > MOST_CALLS) return null;
    for (let n = 0; n < HALVINGS; n += 1) {
      const x = (a[0] + b[0]) / 2;
      if (x === a[0] || x === b[0]) break;
      const middle = at(x);
      if (!defined(middle)) return [edge(a, middle), edge(b, middle)];
      if (Math.abs(middle[1] - a[1]) > Math.abs(b[1] - middle[1])) b = middle;
      else a = middle;
      if (!apart(a, b)) return null;
    }
    return [a, b];
  };

  const pieces = [];
  let piece = null;
  const close = () => {
    // A point that stands alone is not a curve.
    if (piece && piece.at(-1)[0] - piece[0][0] > step * 1e-3) pieces.push(piece);
    piece = null;
  };
  // Samples stay at the same places while the view moves, so curves do not shimmer.
  const first = Math.floor(from / step);
  const last = Math.ceil(to / step);
  let before = at(first * step);
  if (defined(before)) piece = [before];
  for (let n = first + 1; n <= last; n += 1) {
    const point = at(n * step);
    if (defined(before) && defined(point)) {
      const found = gap(before, point);
      if (found) {
        piece.push(found[0]);
        close();
        piece = [found[1]];
      }
      piece.push(point);
    } else if (defined(before)) {
      piece.push(edge(before, point));
      close();
    } else if (defined(point)) {
      const start = edge(point, before);
      const end = pieces.at(-1)?.at(-1);
      // One missing point, as in sin(x)/x at 0.
      const hole = end && start[0] - end[0] < step * 1e-6 && !apart(end, start);
      piece = hole ? pieces.pop() : [];
      piece.push(start, point);
    }
    before = point;
  }
  close();
  return pieces;
}
