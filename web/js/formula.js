// A finished formula, drawn with the same fonts as the fields.
export function formula(latex) {
  const element = document.createElement("math-span");
  element.textContent = latex;
  return element;
}

// Draws the formulas in an element at once. By itself a formula waits until it is
// seen; it has no height till then, and what stands below it jumps.
export function drawFormulas(element) {
  for (const item of element.querySelectorAll("math-span")) item.render();
}
