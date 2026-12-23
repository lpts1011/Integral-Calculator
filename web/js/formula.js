// A finished formula, drawn with the same fonts as the fields.
export function formula(latex) {
  const element = document.createElement("math-span");
  element.textContent = latex;
  return element;
}
