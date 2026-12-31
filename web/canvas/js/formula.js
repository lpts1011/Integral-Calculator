// A finished formula, drawn with the same fonts as the fields.
export function formula(latex) {
  const element = document.createElement("math-span");
  element.textContent = latex;
  return element;
}

// Formulas in a row, such as u = x, dv = ..., each for itself, so that they can go on
// in the next line. What belongs together, as in a matrix, stays whole.
export function formulas(latex) {
  const parts = latex.split(/,\s*\\q?quad(?![a-z])\s*/);
  const count = (part, sign) => part.split(sign).length;
  const whole = (part) => part && [[/\\left(?![a-z])/, /\\right(?![a-z])/], [/\\begin/, /\\end/], ["{", "}"]]
    .every(([opens, closes]) => count(part, opens) === count(part, closes));
  if (parts.length < 2 || !parts.every(whole)) return [formula(latex)];
  return parts.map((part, i) => formula(i < parts.length - 1 ? `${part},` : part));
}

// Draws the formulas in an element at once. By itself a formula waits until it is
// seen; it has no height till then, and what stands below it jumps.
export function drawFormulas(element) {
  for (const item of element.querySelectorAll("math-span")) item.render();
}
