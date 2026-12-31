import assert from "node:assert/strict";
import {test} from "node:test";
import {compile, exactLatex, valueLatex} from "../../canvas/js/compile.js";

const line = (id, kind, js, more = {}) => ({id, kind, js, uses: [], ...more});

test("curves use functions and values of other lines, in any order", () => {
  const {curves, values} = compile([
    line(1, "curve", "(U.a*U.f(x))", {uses: ["a", "f"]}),
    line(2, "function", "(x + U.b)", {name: "f", uses: ["b"]}),
    line(3, "value", "(2*U.b)", {name: "a", uses: ["b"]}),
    line(4, "value", "3", {name: "b"}),
    line(5, "value", "U.f(1)", {uses: ["f"]}),
    line(6, "error", undefined),
  ]);
  assert.equal(curves.get(1)(1), 24);
  assert.equal(curves.get(2)(1), 4);
  assert.deepEqual([...values], [[3, 6], [4, 3], [5, 4]]);
});

test("special functions are there", () => {
  const {curves} = compile([line(1, "curve", "S.gamma(x)")]);
  assert.equal(curves.get(1)(5), 24);
});

test("values are written shortly", () => {
  assert.equal(valueLatex(0.5), "=0.5");
  assert.equal(valueLatex(0.1 + 0.2), "=0.3");
  assert.equal(valueLatex(-7), "=-7");
  assert.equal(valueLatex(Math.PI), "\\approx3.141592654");
  assert.equal(valueLatex(1 / 3), "\\approx0.3333333333");
  assert.equal(valueLatex(2 ** 100), "\\approx1.2676506\\times10^{30}");
  assert.equal(valueLatex(1e-9 / 3), "\\approx3.333333333\\times10^{-10}");
  assert.equal(valueLatex(NaN), "\\text{no real value}");
  assert.equal(valueLatex(Infinity), "\\text{no real value}");
});

test("the exact value stands before the decimal", () => {
  const half = {latex: "\\frac{\\sqrt{2}}{2}", value: Math.SQRT1_2, decimal: false};
  assert.equal(exactLatex(Math.sin(Math.PI / 4), half), "=\\frac{\\sqrt{2}}{2}\\approx0.7071067812");
  assert.equal(exactLatex(0.25, {latex: "\\frac{1}{4}", value: 0.25, decimal: true}), "=\\frac{1}{4}=0.25");
  assert.equal(exactLatex(1, {latex: "1", value: 1, decimal: true}), "=1");
  assert.equal(exactLatex(1.2e-16, {latex: "0", value: 0, decimal: true}), "=0");
  assert.equal(exactLatex(1.6e16, {latex: "\\text{undefined}", value: null}), "\\text{undefined}");
  assert.equal(exactLatex(2, null), null);
  // Never two numbers that contradict each other.
  assert.equal(exactLatex(0.8, half), null);
  assert.equal(exactLatex(NaN, half), null);
  // The page's rounding depends on the numbers in the formula: 10^6 cos(90 degrees).
  const zero = {latex: "0", value: 0, decimal: true};
  assert.equal(exactLatex(1e-5, zero), null);
  assert.equal(exactLatex(7.8e-9, zero), "=0");
  assert.equal(exactLatex(6.1e-11, {...zero, size: 1e6}), "=0");
  assert.equal(exactLatex(-2.3e-7, {...zero, size: 1e9}), "=0");
  assert.equal(exactLatex(1e15 + 1, {latex: "1000000000000001", value: 1e15 + 1, decimal: false}),
    "=1000000000000001\\approx1\\times10^{15}");
});
