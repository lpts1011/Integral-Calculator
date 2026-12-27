// The exact coordinates of the special points on the graph. Python works them out
// (python/exact_points.py); until then, and where there are none, the numbers stay.

const MOST_CURVES = 60;
const MOST_AT_ONCE = 40;
// Two numbers for the same point differ by less than this many pixels.
const SAME = 0.02;

const shown = (text) => Number(text.replace("−", "-"));

export class ExactPoints {
  // For each curve and the ones it meets: the points asked about, {x, y, exact}.
  #known = new Map();
  #asking = "";

  // ask(curve, others, points) gives a promise of what Python says, or of null when
  // it was not asked after all; onFound() when there is something new.
  constructor(ask, onFound) {
    Object.assign(this, {ask, onFound});
  }

  // What is known about each point [x, y] of a curve: null or its two coordinates.
  look(curve, others, points, scale) {
    if (!curve.sides) return points.map(() => null);
    const sides = [curve.sides, others.map((other) => other.sides).filter(Boolean)];
    const key = JSON.stringify(sides);
    if (!this.#known.has(key)) {
      if (this.#known.size >= MOST_CURVES) this.#known.clear();
      this.#known.set(key, []);
    }
    const list = this.#known.get(key);
    const found = points.map(([x, y]) => list.find((point) =>
      Math.abs(point.x - x) * scale < SAME && Math.abs(point.y - y) * scale < SAME));
    const open = points.filter((_, i) => !found[i]).slice(0, MOST_AT_ONCE);
    if (open.length) this.#ask(key, list, sides, open);
    return found.map((point) => point?.exact ?? null);
  }

  async #ask(key, list, sides, points) {
    const name = `${key} ${points}`;
    if (this.#asking === name) return;
    this.#asking = name;
    const answers = await this.ask(...sides, points);
    if (this.#asking === name) this.#asking = "";
    if (!answers) return;
    // "later": the time was up before this point.
    points.forEach(([x, y], i) => {
      if (answers[i] !== "later") list.push({x, y, exact: answers[i]});
    });
    this.onFound();
  }
}

// "(2√2, 8)", or "" when the numbers across and up are exact themselves.
export function exactText(exact, across, up) {
  if (!exact) return "";
  const same = [across, up].every((text, i) => exact[i][2] && shown(text) === exact[i][1]);
  return same ? "" : `(${exact[0][0]}, ${exact[1][0]})`;
}
