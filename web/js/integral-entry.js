// Typing an integral: its boxes, and Tab through them in reading order.
const BOX = "\\placeholder{}";
export const TEMPLATE = `\\int_{${BOX}}^{${BOX}}${BOX}\\,dx`;

export const isIntegral = (latex) => /^\s*\\int(?![a-z])/.test(latex);

// field.focus() takes effect only after 60 ms, and keys typed meanwhile are
// lost. The part of the field that receives the keys takes the focus at once.
export function focusField(field) {
  const sink = field.shadowRoot?.querySelector(".ML__keyboard-sink");
  if (sink) sink.focus({preventScroll: true});
  else field.focus();
}

// Puts the caret in the lower limit. MathLive keeps the upper one first.
function startAtLowerLimit(field) {
  const before = field.position;
  field.executeCommand("moveToOpposite");
  if (field.position < before) field.executeCommand("moveToOpposite");
}

export function insertIntegral(field) {
  focusField(field);
  field.insert(TEMPLATE, {selectionMode: "placeholder", format: "latex"});
  startAtLowerLimit(field);
}

// MathLive turns a typed "int" into the limits alone; this adds the other boxes.
export function completeIntegral(field) {
  if (field.value !== `\\int_{${BOX}}^{${BOX}}`) return;
  field.value = "";
  insertIntegral(field);
}

// MathLive turns a typed dy/dx into d·y/dx and leaves the caret under the bar, so that
// "=" would land there as well. This makes one fraction of it and goes on after it.
export function completeSlope(field) {
  if (!/^\\differentialD\s*\\frac\{y\}\{\\differentialD\s*x\}$/.test(field.value)) return;
  field.value = "\\frac{dy}{dx}";
  field.position = field.lastOffset;
}

const LETTER = "(?:[A-Za-z]|\\\\[a-z]+)\\s*";
const ORDER = "(?:\\^(?:\\{\\d+\\}|\\d))?\\s*";
// d/dx with nothing after the x, and also d^2/dx^2 or 3d/dx.
const DERIVATIVE = new RegExp(
  `^\\\\frac\\{[^{}]*?d\\s*${ORDER}\\}\\{(?:\\\\differentialD|d)\\s*(${LETTER})(${ORDER})\\}$`);

// After d/dx the caret is still under the bar. What is typed next belongs after the
// fraction: a bracket always, and a letter or a number behind dx. Behind dt or da a
// letter may still make theta or alpha.
export function leaveDerivative(field, event) {
  if (!field.selectionIsCollapsed || !/^[(A-Za-z0-9\\|]$/.test(event.key)) return;
  // The fraction comes right after the end of what is under its bar, and one place
  // later from inside the exponent there. The caret itself must not be moved to find
  // out: MathLive would forget the letters of "theta" typed so far.
  const from = field.position;
  for (const step of [1, 2]) {
    if (from + step > field.lastOffset) return;
    const latex = field.getElementInfo(from + step)?.latex || "";
    const [, letter, order] = DERIVATIVE.exec(latex.trim()) || [];
    if (!letter || (step === 2 && !order.trim())) continue;
    const sure = event.key === "(" || order.trim() || (/^[xyz]\s*$/.test(letter) && event.key !== "i");
    // This command also ends a shortcut that has begun: "xx" would become a times sign.
    for (let i = 0; sure && i < step; i += 1) field.executeCommand("moveAfterParent");
    return;
  }
}

function select(field, from, to) {
  field.selection = {ranges: [[from, to]]};
}

// The position just after the integral sign and its limits.
function afterLimits(field) {
  for (let i = 1; i <= field.lastOffset; i += 1) {
    if (field.getElementInfo(i)?.depth === 0) return i;
  }
  return field.lastOffset;
}

// Lower limit, upper limit, function, variable. False leaves Tab to MathLive.
export function handleTab(field) {
  if (!isIntegral(field.getValue("latex"))) return false;
  const last = field.lastOffset;
  const start = afterLimits(field);
  const at = field.position;
  if (at < start) {
    field.executeCommand("moveToOpposite");
    if (field.position < at) return true;
    // It was the upper limit already: go on to the function.
    const empty = field.getValue(start, start + 1, "latex") === BOX;
    select(field, start, empty ? start + 1 : start);
    return true;
  }
  // The variable is the last letter, after d.
  if (at >= last || !/d$/.test(field.getValue(start, last - 1, "latex").trim())) return false;
  select(field, last - 1, last);
  return true;
}
