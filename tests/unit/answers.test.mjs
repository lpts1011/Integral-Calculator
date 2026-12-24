import assert from "node:assert/strict";
import {test} from "node:test";
import {answerParts} from "../../web/js/answers.js";

const labels = {recognized_note: "Recognised.", exact_too_complex: "Too complex."};
const done = (exact, result) =>
  answerParts({status: "done", result: {model: {exact, result}}}, labels);
const latex = (parts) => parts.map((part) => part.latex || part.text);

test("an exact form comes with its number, unless that says nothing new", () => {
  assert.deepEqual(latex(done({latex: "\\frac{1}{3}"}, {latex: "\\approx 0.333333333333"})),
    ["=\\frac{1}{3}", "\\approx 0.333333333333"]);
  assert.deepEqual(latex(done({latex: "-2"}, {latex: "\\approx -2"})), ["=-2"]);
  assert.deepEqual(latex(done({latex: "5.0"}, {latex: "\\approx 5"})), ["=5"]);
  assert.deepEqual(latex(done({latex: "2.35"}, {latex: "\\approx 2.35"})), ["=2.35"]);
});

test("an antiderivative stands alone", () => {
  assert.deepEqual(latex(done({latex: "x + C"}, {latex: "F(x) = x + C"})), ["=x + C"]);
});

test("a number without an exact form says so", () => {
  assert.deepEqual(latex(done({text_key: "not_available"}, {latex: "\\approx 0.78"})),
    ["\\approx 0.78", "No exact form was found."]);
  assert.deepEqual(latex(done({text_key: "exact_too_complex"}, {latex: "\\approx 0.78"})),
    ["\\approx 0.78", "Too complex."]);
  assert.deepEqual(
    latex(done({latex: "\\pi", note_key: "recognized_note"}, {latex: "\\approx 3.14"})),
    ["=\\pi", "\\approx 3.14", "Recognised."]);
});

test("an error estimate has its own row", () => {
  assert.deepEqual(
    latex(done({text_key: "not_available"}, {latex: "\\approx 0.78 \\quad (\\pm 3 \\cdot 10^{-11})"})),
    ["\\approx 0.78", "(\\pm 3 \\cdot 10^{-11})", "No exact form was found."]);
});

test("other states", () => {
  assert.deepEqual(latex(done({text_key: "not_available"}, {text_key: "divergent"})), ["Divergent"]);
  assert.deepEqual(answerParts(null, labels), []);
  const [waiting] = answerParts({status: "solving"}, labels);
  assert.deepEqual(waiting, {text: "Calculating...", action: "cancel"});
  const estimate = {model: {result: {latex: "\\approx 2"}}};
  assert.deepEqual(latex(answerParts({status: "solving", estimate}, labels)),
    ["\\approx 2", "Looking for an exact form..."]);
  assert.equal(answerParts({status: "cancelled"}, labels)[0].action, "retry");
  assert.deepEqual(answerParts({status: "failed", error: "No."}, labels), [{text: "No.", bad: true}]);
});
