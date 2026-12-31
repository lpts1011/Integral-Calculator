import assert from "node:assert/strict";
import {test} from "node:test";
import {compile, valueLatex} from "../../canvas/js/compile.js";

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
