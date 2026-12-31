import assert from "node:assert/strict";
import {test} from "node:test";
import {answerParts, liveParts} from "../../canvas/js/answers.js";
import {compile} from "../../canvas/js/compile.js";
import {replaceLimit} from "../../canvas/js/limits.js";
import {dependents, liveNumber, sliderOf} from "../../canvas/js/live.js";
import {coordinate} from "../../canvas/js/marks.js";
import {decimal, numberText} from "../../canvas/js/number.js";
import {rangeFor, stepFor} from "../../canvas/js/slider.js";

test("a limit is replaced however it is written", () => {
  const cases = [
    ["\\int_0^1x^2\\,dx", 1, "\\int_0^{2.5}x^2\\,dx"],
    ["\\int_0^1x_1^2\\,dx", 0, "\\int_{2.5}^1x_1^2\\,dx"],
    ["\\int_{-\\frac{1}{2}}^{\\sqrt{2}}x\\,dx", 0, "\\int_{2.5}^{\\sqrt{2}}x\\,dx"],
    ["\\int_{-\\frac{1}{2}}^{\\sqrt{2}}x\\,dx", 1, "\\int_{-\\frac{1}{2}}^{2.5}x\\,dx"],
    ["\\int_0^\\pi x\\,dx", 1, "\\int_0^{2.5} x\\,dx"],
    ["\\int^1_0x\\,dx", 0, "\\int^1_{2.5}x\\,dx"],
    // Without limits, the first power belongs to the function.
    ["\\int x^2\\,dx", 1, "\\int x^2\\,dx"],
  ];
  for (const [latex, index, expected] of cases) {
    assert.equal(replaceLimit(latex, index, "2.5"), expected);
  }
});

test("ranges and steps of a slider", () => {
  assert.deepEqual(rangeFor(2, null), [-10, 10]);
  assert.deepEqual(rangeFor(-37, null), [-100, 100]);
  assert.deepEqual(rangeFor(3, [0, 1]), [0, 3]);
  assert.equal(stepFor([-10, 10]), 0.1);
  assert.equal(stepFor([0, 1]), 0.005);
  assert.equal(stepFor([-100, 100]), 1);
});

test("numbers are written without rounding noise", () => {
  assert.equal(decimal(0.1 + 0.2, 0.1), "0.3");
  assert.equal(decimal(-0.04, 0.1), "0");
  assert.equal(decimal(1200, 100), "1200");
  assert.equal(decimal(-2.5, 0.01), "-2.5");
  assert.equal(numberText(-1 / 3, 6), "−0.333333");
  assert.equal(numberText(1.5e-7, 6), "1.5×10⁻⁷");
  assert.equal(coordinate(Math.PI, 60), "3.1416");
  assert.equal(coordinate(-1e-12, 60), "0");
});

const LINES = [
  {id: 1, kind: "value", name: "a", js: "2", uses: [], slider: true},
  {id: 2, kind: "value", name: "b", js: "(2*U.a)", uses: ["a"]},
  {id: 3, kind: "function", name: "f", js: "(x*U.b)", uses: ["b"]},
  {id: 4, kind: "integral", js: "U.f(x)", uses: ["a", "f"], limits: ["0", "U.a"]},
  {id: 5, kind: "integral", js: "(1/x)", uses: [], limits: ["(-1)", "1"]},
  {id: 6, kind: "equation", js: "S.difference(y, U.a)", uses: ["a"]},
];

test("what changes with a slider, and the numbers meanwhile", () => {
  const results = new Map(LINES.map((line) => [line.id, line]));
  assert.deepEqual([...dependents(results, 1)].sort(), [1, 2, 3, 4, 6]);
  assert.deepEqual([...dependents(results, 5)], [5]);
  assert.equal(sliderOf(results, "U.a"), 1);
  assert.equal(sliderOf(results, "U.b"), undefined);
  assert.equal(sliderOf(results, "(2*U.a)"), undefined);
  const compiled = compile(LINES);
  assert.ok(Math.abs(liveNumber(compiled, 4) - 8) < 1e-6);
  assert.equal(liveNumber(compiled, 5), null);
  assert.equal(compiled.equations.get(6)(7, 5), 3);
});

test("the number of a drag stays until there is a better one", () => {
  assert.deepEqual(liveParts(null), [{text: "Let go to calculate."}]);
  assert.deepEqual(liveParts(0.25), [{number: "≈ 0.25"}]);
  assert.equal(answerParts({status: "waiting"}, {}, 0.25)[0].number, "≈ 0.25");
  assert.equal(answerParts({status: "waiting"}, {}, null)[0].text, "Calculating...");
});
