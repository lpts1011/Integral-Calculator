// The examples and the math keyboard of Integral Calculator, with a few examples of
// what only this page can do. #0 is the selection, #? an empty box.
const BLANK = "\\int_{\\placeholder{}}^{\\placeholder{}}";

export const EXAMPLES = [
  {lines: ["\\int_0^1x^2\\,dx"]},
  {lines: [`${BLANK}\\sin\\left(x\\right)\\,dx`]},
  {lines: ["\\int_0^{\\pi}\\sin\\left(20x\\right)\\,dx"], method: "Adaptive Simpson"},
  {lines: ["a=2", "\\int_0^1a\\cdot x\\,dx"], note: "with a slider for a"},
  {lines: ["\\int_1^{\\infty}\\frac{1}{x^2}\\,dx"]},
  {lines: [`${BLANK}\\frac{1}{x^8+1}\\,dx`], note: "found by Giac"},
  {lines: ["\\int_{-1}^1\\frac{1}{x}\\,dx"], note: "divergent, with a principal value"},
  {lines: ["f\\left(x\\right)=x\\sin\\left(x\\right)", "\\int_0^3f\\left(x\\right)\\,dx"],
    note: "a function of another line"},
  {lines: ["\\int_0^1t\\cdot x\\,dt"], constants: {x: "2"}, note: "over t, with x as a constant"},
  {lines: ["f\\left(x\\right)=x^3-3x", "y=f'\\left(x\\right)"], note: "a function and its derivative"},
  {lines: ["\\frac{dy}{dx}=x-y"], domain: {x: ["-4", "4"], y: ["-3", "3"]}, note: "a slope field, with its domain and range"},
  {lines: ["x^2+y^2=9", "y=2\\sin\\left(x\\right)"], note: "click a curve for its special points"},
];

const call = (name) => `\\${name}\\left(#0\\right)`;
const named = (name) => `\\operatorname{${name}}\\left(#0\\right)`;

// [label, LaTeX, what it does, "command" for a key that is not inserted].
export const KEYS = {
  Common: [
    ...["sin", "cos", "tan", "exp"].map((name) => [name, call(name), `Insert ${name}`]),
    ["ln", call("ln"), "Insert the natural logarithm"],
    ["log₁₀", "\\log_{10}\\left(#0\\right)", "Insert the logarithm to base 10"],
    ["a/b", "\\frac{#@}{#?}", "Insert a fraction"],
    ["√x", "\\sqrt{#0}", "Insert a square root"],
    ["xⁿ", "#@^{#?}", "Insert a power"],
    ["eˣ", "e^{#0}", "Insert e to a power"],
    ["( )", "\\left(#0\\right)", "Insert parentheses"],
    ["|x|", "\\left|#0\\right|", "Insert absolute value"],
    ["←", "moveToPreviousChar", "Move cursor left", "command"],
    ["→", "moveToNextChar", "Move cursor right", "command"],
    ["⌫", "deleteBackward", "Delete backward", "command"],
    ["Del", "deleteForward", "Delete forward", "command"],
  ],
  "Trig / Functions": [
    ...["asin", "acos", "atan"].map((name) => [name, named(name), `Insert ${name}`]),
    ...["sinh", "cosh", "tanh"].map((name) => [name, call(name), `Insert ${name}`]),
    ...["asinh", "acosh", "atanh", "sign", "floor", "ceil"].map(
      (name) => [name, named(name), `Insert ${name}`]),
    ["Min", "\\min\\left(#0,#?\\right)", "Insert minimum"],
    ["Max", "\\max\\left(#0,#?\\right)", "Insert maximum"],
    ["cases", "\\operatorname{Piecewise}\\left(\\left(#0,#?\\right),\\left(#?,\\operatorname{True}\\right)\\right)",
      "Insert a function in pieces: (value, condition), then the value everywhere else"],
    ["Γ", "\\Gamma\\left(#0\\right)", "Insert the gamma function"],
    ["erf", named("erf"), "Insert the error function"],
  ],
  "Powers / Roots": [
    ["a/b", "\\frac{#@}{#?}", "Insert a fraction"],
    ["1/x", "\\frac{1}{#0}", "Insert a reciprocal"],
    ["√x", "\\sqrt{#0}", "Insert a square root"],
    ["ⁿ√x", "\\sqrt[#?]{#0}", "Insert an nth root"],
    ["x²", "#@^2", "Square"],
    ["xⁿ", "#@^{#?}", "Insert a power"],
    ["x⁻¹", "#@^{-1}", "Insert a reciprocal power"],
    ["eˣ", "e^{#0}", "Insert e to a power"],
    ["10ˣ", "10^{#0}", "Insert 10 to a power"],
  ],
  Symbols: [
    ["x", "x", "Insert x"],
    ["y", "y", "Insert y"],
    ["π", "\\pi", "Insert pi"],
    ["e", "e", "Insert Euler's number"],
    ["∞", "\\infty", "Insert infinity"],
    ["−∞", "-\\infty", "Insert negative infinity"],
    ["( )", "\\left(#0\\right)", "Insert parentheses"],
    ["|x|", "\\left|#0\\right|", "Insert absolute value"],
    [",", ",", "Insert comma"],
    ["=", "=", "Insert equals"],
    ["<", "<", "Insert less than, for a condition"],
    [">", ">", "Insert greater than, for a condition"],
    ["d/dx", "\\frac{d}{dx}\\left(#0\\right)", "Insert a derivative"],
    ["dy/dx", "\\frac{dy}{dx}=", "Insert dy/dx =, for a slope field"],
    ["θ", "\\theta", "Insert theta"],
    ["α", "\\alpha", "Insert alpha"],
  ],
};
