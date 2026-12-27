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
  Piecewise: "\\operatorname{Piecewise}",
  piecewise: "\\operatorname{Piecewise}",
  True: "\\operatorname{True}",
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
  const after = afterParent(field);
  return after !== field.position && /^\\left(?![a-z])/.test(field.getElementInfo(after)?.latex || "");
}

// The position after the bracket, exponent, fraction or root around the caret,
// which stays where it is.
function afterParent(field) {
  const at = field.position;
  field.executeCommand("moveAfterParent");
  const after = field.position;
  field.position = at;
  return after;
}

const NAMES = "log|ln|sin|cos|tan|sec|csc|cot|sinh|cosh|tanh|sech|csch|coth|exp"
  + "|arcsin|arccos|arctan|operatorname\\{\\w+\\}";
const BASE_OR_POWER = new RegExp(`\\\\(${NAMES})(_|\\^)(\\{[^{}]+\\}|[^{}\\s])$`);

// In sin^2(x) and log_2(x) the bracket belongs to the function, not to the 2.
function openAfterPower(field, event) {
  if (event.key !== "(" || !field.selectionIsCollapsed) return;
  const after = afterParent(field);
  if (after === field.position) return;
  const [, , sign, inside] = BASE_OR_POWER.exec(field.getValue(0, after, "latex")) || [];
  if (sign === "_" || /^\{?-?\d+\}?$/.test(inside || "")) field.position = after;
}

// MathLive takes "|" for a backslash, because it is on the same key.
function bar(field, event) {
  if (event.key !== "|") return false;
  const at = field.position;
  const after = afterParent(field);
  const inside = field.selectionIsCollapsed && after === at + 1
    && /^\\left(\||\\vert)/.test(field.getElementInfo(after)?.latex || "");
  const before = (field.getElementInfo(at)?.latex || "").trim();
  const empty = before.startsWith("\\placeholder");
  // At the end of |x it closes; after | or x + it opens another one.
  if (inside && before && !empty && !/^([-+=(]|\\cdot|\\times)$/.test(before)) field.position = after;
  else {
    if (empty && field.selectionIsCollapsed) field.selection = {ranges: [[at - 1, at]]};
    field.insert("\\left|#0\\right|", {format: "latex", selectionMode: "placeholder"});
  }
  return true;
}

// Call once the field is on the page.
export function improveTyping(field) {
  field.inlineShortcuts = {...field.inlineShortcuts, ...SHORTCUTS};
  field.addEventListener("pointerdown", () => digitBefore.set(field, false));
}

// True when the key is done with. Keys with ctrl, alt or cmd do not come here.
export function handleTyping(field, event) {
  const extended = extendExponent(field, event);
  openAfterPower(field, event);
  return extended || bar(field, event) || divide(field, event) || stayInBracket(field, event);
}
