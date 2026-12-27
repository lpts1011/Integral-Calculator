// The animation that explains a definite integral: a line moves from the lower to
// the upper limit, and the area up to it is added or taken away. Texts and speeds
// are those of Integral Calculator.
import {numberText} from "./number.js";
import {integrate} from "./quadrature.js";

export const SPEEDS = [0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
const SECONDS = 5;
const PIECES = 200;

// The area up to PIECES places between the limits, or null when it is not reliable.
export function sweepData(fn, from, to) {
  if (![from, to].every(Number.isFinite) || from === to) return null;
  const sums = [0];
  for (let i = 0; i < PIECES; i += 1) {
    const [a, b] = [i, i + 1].map((n) => from + ((to - from) * n) / PIECES);
    let piece = integrate(fn, a, b);
    // Where the function is zero there is nothing to add.
    if (piece === null && [.1, .3, .5, .7, .9].every((t) => fn(a + (b - a) * t) === 0)) piece = 0;
    if (piece === null) return null;
    sums.push(sums[i] + piece);
  }
  return {from, to, sums, fn};
}

// The area from the lower limit to x.
export function areaAt({from, to, sums, fn}, x) {
  const place = Math.min(1, Math.max(0, (x - from) / (to - from))) * PIECES;
  const whole = Math.min(PIECES - 1, Math.floor(place));
  const start = from + ((to - from) * whole) / PIECES;
  const rest = place === whole ? 0 : integrate(fn, start, from + ((to - from) * place) / PIECES);
  return sums[whole] + (rest ?? (place - whole) * (sums[whole + 1] - sums[whole]));
}

const signed = (value) => `${value < 0 || Math.abs(value) < 5e-13 ? "" : "+"}${
  numberText(Math.abs(value) < 5e-13 ? 0 : value, 6)}`;

export class Sweep {
  speed = 1;
  data = null;
  #progress = 0;
  #last = 0;
  #frame = 0;

  // onChange(state) after each step: null when there is nothing to show, else
  // {at, from, playing, title, hint, adding}.
  constructor(onChange) {
    this.onChange = onChange;
  }

  get playing() {
    return this.#frame !== 0;
  }

  // False when the area cannot be worked out reliably.
  start(fn, from, to, total) {
    this.stop();
    this.data = sweepData(fn, from, to);
    if (!this.data) return false;
    this.total = total ?? this.data.sums.at(-1);
    this.#progress = 0;
    this.#last = performance.now();
    this.#frame = requestAnimationFrame(this.#step);
    return true;
  }

  stop() {
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
    if (!this.data) return;
    this.data = null;
    this.onChange(null);
  }

  #step = (now) => {
    const passed = Math.min(100, Math.max(0, now - this.#last)) / 1000;
    this.#last = now;
    const {from, to, fn} = this.data;
    this.#progress += (passed * this.speed) / SECONDS;
    if (this.#progress >= 1) {
      this.#frame = 0;
      this.end();
      return;
    }
    const at = from + (to - from) * this.#progress;
    const [above, forward] = [fn(at) >= 0, to > from];
    const hint = forward
      ? (above ? "Curve above the x-axis: adding" : "Curve below the x-axis: subtracting")
      : (above ? "Right to left, curve above the x-axis: subtracting"
        : "Right to left, curve below the x-axis: adding");
    this.#frame = requestAnimationFrame(this.#step);
    this.onChange({
      at, from, playing: true, title: `Area so far: ${signed(areaAt(this.data, at))}`, hint,
      adding: above === forward});
  };

  // The whole area with the value of the integral.
  end() {
    if (!this.data || this.playing) return;
    this.onChange({
      at: this.data.to, from: this.data.from, playing: false,
      title: `Total: ${numberText(this.total, 10)}`,
      hint: "This total is the value of the integral. Move the mouse over the graph to move the line."});
  }

  // After the sweep the line follows the pointer.
  follow(x) {
    if (!this.data || this.playing) return;
    const {from, to} = this.data;
    const at = Math.min(Math.max(from, to), Math.max(Math.min(from, to), x));
    this.onChange({
      at, from, playing: false, title: `Area so far: ${signed(areaAt(this.data, at))}`,
      hint: `From x = ${numberText(from, 4)} to x = ${numberText(at, 4)}`});
  }
}
