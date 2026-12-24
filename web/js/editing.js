// Typing fixes for MathLive, taken over from Integral-Calculator-Web.
const INVERSE_NAMES = Object.fromEntries(
  ["asin", "acos", "atan", "asec", "acsc", "acot", "asinh", "acosh", "atanh", "acoth"]
    .map((name) => [name, `\\operatorname{${name}}`]));

// MathLive turns "in" into the "element of" sign, log into log with a base, and
// floor, ceil and mod into signs whose brackets take in too much.
const SHORTCUTS = {
  inf: "\\infty",
  log: "\\log",
  floor: "\\operatorname{floor}",
  ceil: "\\operatorname{ceil}",
  mod: "\\operatorname{mod}",
  sign: "\\operatorname{sign}",
  erf: "\\operatorname{erf}",
  erfc: "\\operatorname{erfc}",
  // Without these, atan(x) is read as a·tan(x).
  ...INVERSE_NAMES,
};

// For sin(x)^2 and "/", MathLive puts only (x)^2 over the bar, so the editor
// would show and read sin of a fraction. Select the function as well.
const FUNCTION_BEFORE = new RegExp(
  String.raw`^\\(sin|cos|tan|sec|csc|cot|arcsin|arccos|arctan|arcsec|arccsc|arccot|sinh|cosh|tanh|`
  + String.raw`sech|csch|coth|arsinh|arcosh|artanh|ln|log|exp|max|min)`
  + String.raw`(\^(\{[^{}]*\}|.))?\s*\\left\((.*)\\right\)(\^(\{[^{}]*\}|.))?$`, "s");

export function selectFunctionBefore(field) {
  if (!field.selectionIsCollapsed) return false;
  const end = field.position;
  // Positions inside another bracket, exponent or fraction have a different depth.
  const depthAt = (position) => field.getElementInfo(position).depth;
  const level = depthAt(end);
  for (let from = end - 1; from >= 0 && depthAt(from) >= level; from -= 1) {
    if (depthAt(from) > level) continue;
    const match = FUNCTION_BEFORE.exec(field.getValue(from, end, "latex"));
    if (!match) continue;
    // The bracket that closes last must be the one that opened first.
    let depth = 0;
    const crossed = [...match[4].matchAll(/\\(left|right)(?![a-z])/g)]
      .some(([, side]) => (depth += side === "left" ? 1 : -1) < 0);
    if (crossed || depth !== 0) continue;
    field.selection = {ranges: [[from, end]], direction: "forward"};
    return true;
  }
  return false;
}

const digitBefore = new WeakMap();

// MathLive leaves the exponent after its first digit, so x^10 became x^1 times 0.
// A digit typed straight after such a digit goes on in the exponent.
function extendExponent(field, event) {
  const digit = /^[0-9]$/.test(event.key);
  const follows = digitBefore.get(field);
  digitBefore.set(field, digit);
  if (!digit || !follows || !field.selectionIsCollapsed) return false;
  const end = field.position;
  if (!/^\^(\{[0-9]+\}|[0-9])$/.test(field.getElementInfo(end)?.latex || "")) return false;
  field.position = end - 1;
  field.insert(event.key, {format: "latex", selectionMode: "after"});
  field.position = end + 1;
  return true;
}

function divide(field, event) {
  if (event.key !== "/" || !selectFunctionBefore(field)) return false;
  field.insert("\\frac{#@}{#?}", {
    format: "latex", insertionMode: "replaceSelection", selectionMode: "placeholder",
  });
  return true;
}

// Space leaves an exponent, a fraction or a root. MathLive also leaves a bracket,
// so cos(x y) became cos(x) y); here it does nothing inside one.
function stayInBracket(field, event) {
  if (event.key !== " " || !field.selectionIsCollapsed) return false;
  const at = field.position;
  field.executeCommand("moveAfterParent");
  const after = field.position;
  field.position = at;
  return after !== at && /^\\left(?![a-z])/.test(field.getElementInfo(after)?.latex || "");
}

// Call once the field is on the page.
export function improveTyping(field) {
  field.inlineShortcuts = {...field.inlineShortcuts, ...SHORTCUTS};
  field.addEventListener("pointerdown", () => digitBefore.set(field, false));
}

// True when the key is done with. Keys with ctrl, alt or cmd do not come here.
export function handleTyping(field, event) {
  const extended = extendExponent(field, event);
  return extended || divide(field, event) || stayInBracket(field, event);
}
