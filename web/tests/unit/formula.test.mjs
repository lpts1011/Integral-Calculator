import assert from "node:assert/strict";
import {test} from "node:test";
import {formulas} from "../../canvas/js/formula.js";

globalThis.document = {createElement: () => ({})};
const split = (latex) => formulas(latex).map(({textContent}) => textContent);

test("a row of formulas can break between them, and only there", () => {
  assert.deepEqual(split("u=x,\\quad dv=\\left(e^x\\right)\\,dx,\\quad v=e^x"),
    ["u=x,", "dv=\\left(e^x\\right)\\,dx,", "v=e^x"]);
  assert.deepEqual(split("u=x,\\quad du=\\left(\\cos{\\left(x \\right)}\\right)\\,dx"),
    ["u=x,", "du=\\left(\\cos{\\left(x \\right)}\\right)\\,dx"]);
  for (const latex of ["\\int f(x,y)\\,dx", "\\frac{a,\\quad b}{c}", "a\\quad b",
    "\\begin{cases}1,\\quad x>0\\\\0,\\quad x<0\\end{cases}", "\\left(a,\\quad b\\right)"]) {
    assert.deepEqual(split(latex), [latex]);
  }
});
