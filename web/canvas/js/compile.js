// Turns what the line reader wrote (see python/js_printer.py) into functions.
import {bindGrid} from "./numerics.js";
import * as special from "./special.js";

// The same formulas come back with every key and every step of a slider.
const MOST_KEPT = 400;
const made = new Map();

function make(js) {
  let code = made.get(js);
  if (!code) {
    if (made.size >= MOST_KEPT) made.clear();
    code = new Function("S", "U", "x", "y", `return ${js};`);
    made.set(js, code);
  }
  return code;
}

// A formula that uses no other line, such as an antiderivative.
export const compileAlone = (js) => {
  const code = make(js);
  return (x) => code(special, {}, x);
};

export function compile(results) {
  // U holds what the lines define: U.f(x) for functions, U.a for values.
  const defined = {};
  const curves = new Map();
  // Equations in x and y: zero where the two sides are equal.
  const equations = new Map();
  // The right sides of dy/dx = ..., as functions of x and y.
  const slopes = new Map();
  const values = new Map();
  // The limits of the definite integrals: id -> [from, to].
  const limits = new Map();
  const named = new Map(results.filter((line) => line.name && line.js).map((line) => [line.name, line]));
  const done = new Set();

  const build = (line) => {
    if (!line || done.has(line.id)) return;
    done.add(line.id);
    // The reader has already refused definitions that go round in a circle.
    line.uses.forEach((name) => build(named.get(name)));
    const code = make(line.js);
    if (line.kind === "equation") {
      equations.set(line.id, bindGrid((x, y) => code(special, defined, x, y), line.grid, defined));
    } else if (line.kind === "slopes") {
      slopes.set(line.id, (x, y) => code(special, defined, x, y));
    } else if (line.kind === "value") {
      const value = code(special, defined);
      values.set(line.id, value);
      if (line.name) defined[line.name] = value;
    } else {
      const curve = (x) => code(special, defined, x);
      curves.set(line.id, bindGrid(curve, line.grid, defined));
      if (line.name) defined[line.name] = curve;
      if (line.limits) {
        limits.set(line.id, line.limits.map((js) => make(js)(special, defined)));
      }
    }
  };
  const active = results.filter((line) => line.js);
  active.forEach(build);
  // In the order of the lines, not of the definitions.
  const sorted = (map) => new Map(active.filter(({id}) => map.has(id)).map(({id}) => [id, map.get(id)]));
  return {curves: sorted(curves), values: sorted(values), equations, slopes, limits};
}

const DIGITS = 10;

export function valueLatex(value) {
  if (!Number.isFinite(value)) return "\\text{no real value}";
  const short = Number(value.toPrecision(DIGITS));
  const same = Math.abs(short - value) <= 1e-15 * Math.abs(value) * 4;
  let text = String(short);
  const size = Math.abs(short);
  if (size && (size >= 1e12 || size < 1e-4)) {
    const [digits, power] = short.toExponential().split("e");
    text = `${digits}\\times10^{${Number(power)}}`;
  }
  return `${same ? "=" : "\\approx"}${text}`;
}

// "= √2/2 ≈ 0.7071067812" from the page's number and what exact_values.py says about it.
export function exactLatex(value, exact) {
  if (!exact) return null;
  if (exact.value === null) return exact.latex;
  // Both work out the same formula. If they differ, something is wrong with one of them, or
  // the exact value belongs to where a slider was before. NaN is always different.
  // A root makes the rounding of a 0 larger: sqrt(cos(pi/2)) is 8e-9 for the page.
  const rounding = Math.max(1e-9 * Math.abs(exact.value), exact.value ? 1e-12 : 1e-7, 1e-14 * (exact.size ?? 1));
  if (!(Math.abs(exact.value - value) <= rounding)) return null;
  const whole = `=${exact.latex}`;
  const number = valueLatex(exact.value);
  if (number === whole) return whole;
  return `${whole}${exact.decimal && number.startsWith("=") ? number : number.replace(/^=/, "\\approx")}`;
}
