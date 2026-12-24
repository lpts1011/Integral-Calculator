import assert from "node:assert/strict";
import {test} from "node:test";
import "../../../python/math_editor/resources/field-text.js";

const fromText = globalThis.FieldText.show;

const same = (pairs) => {
  for (const [text, latex] of pairs) assert.equal(fromText(text, () => "other"), latex, text);
};

test("fractions, powers and brackets", () => same([
  ["sin(1/x)/x", "\\frac{\\sin\\left(\\frac{1}{x}\\right)}{x}"],
  ["x^(-99/100)", "x^{-\\frac{99}{100}}"],
  ["x**2", "x^{2}"],
  ["(a/b)^2", "\\left(\\frac{a}{b}\\right)^{2}"],
  ["x/(x*(x+1))", "\\frac{x}{x\\cdot \\left(x+1\\right)}"],
  ["a/b/c", "\\frac{\\frac{a}{b}}{c}"],
  ["2^3^x", "2^{3^{x}}"],
  ["(2^3)^x", "\\left(2^{3}\\right)^{x}"],
  ["-x^2", "-x^{2}"],
  ["(-x)^2", "\\left(-x\\right)^{2}"],
  ["a-(b-c)", "a-\\left(b-c\\right)"],
  ["-(a+b)", "-\\left(a+b\\right)"],
  ["a+(-b)", "a+\\left(-b\\right)"],
  ["2*(-x)", "2\\cdot \\left(-x\\right)"],
  ["2*-x", "2\\cdot \\left(-x\\right)"],
  ["x^-2", "x^{-2}"],
  ["(x+1)(x-1)", "\\left(x+1\\right)\\cdot \\left(x-1\\right)"],
]));

test("numbers and names", () => same([
  ["2*x", "2x"],
  ["2x", "2x"],
  ["2*3", "2\\cdot 3"],
  ["2*pi", "2\\cdot \\pi"],
  ["a*x^2+b", "a\\cdot x^{2}+b"],
  ["1.5e-3*x", "1.5\\cdot 10^{-3}\\cdot x"],
  ["-inf", "-\\infty"],
  ["oo", "\\infty"],
  ["theta+a_12", "\\theta +a_{12}"],
  ["x*(x+1)", "x\\cdot \\left(x+1\\right)"],
  ["x(x+1)", "x\\cdot \\left(x+1\\right)"],
]));

test("functions", () => same([
  ["exp(-x^2)", "e^{-x^{2}}"],
  ["exp(x)^2", "\\left(e^{x}\\right)^{2}"],
  ["sin(x)^2", "\\sin\\left(x\\right)^{2}"],
  ["atan(x)/(1+x^2)", "\\frac{\\operatorname{atan}\\left(x\\right)}{1+x^{2}}"],
  ["sqrt(tan(x))", "\\sqrt{\\tan\\left(x\\right)}"],
  ["cbrt(x)", "\\sqrt[3]{x}"],
  ["Abs(x-1)", "\\left|x-1\\right|"],
  ["floor(5/2)", "\\operatorname{floor}\\left(\\frac{5}{2}\\right)"],
  ["gamma(x)", "\\Gamma\\left(x\\right)"],
  ["2*zeta(3)", "2\\cdot \\zeta\\left(3\\right)"],
  ["|x|/x", "\\frac{\\left|x\\right|}{x}"],
  ["a=2, b=sin(1)/3", "a=2,b=\\frac{\\sin\\left(1\\right)}{3}"],
  ["log(x,2)", "\\log\\left(x,2\\right)"],
  ["Piecewise((x, x<1), (1, True))",
    "\\operatorname{Piecewise}\\left(\\left(x,x<1\\right),\\left(1,\\operatorname{True}\\right)\\right)"],
]));

test("what cannot be read goes to the other converter", () => same([
  ["besselj(0,x)", "other"], ["x+", "other"], ["|x", "other"], ["(x", "other"], ["", ""],
]));
