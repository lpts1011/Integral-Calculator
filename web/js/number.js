const SUPERSCRIPTS = {"-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹"};

export const powerOfTen = (exponent) =>
  `×10${[...String(Number(exponent))].map((c) => SUPERSCRIPTS[c]).join("")}`;

// A number as plain text with at most `digits` digits, such as −1.5 or 2×10⁻⁷.
export function numberText(value, digits) {
  const short = Number(value.toPrecision(digits));
  const size = Math.abs(short);
  let text = String(size);
  if (size && (size >= 1e9 || size < 1e-4)) {
    const [mantissa, exponent] = size.toExponential().split("e");
    text = `${mantissa}${powerOfTen(exponent)}`;
  }
  return short < 0 ? `−${text}` : text;
}

// The multiple of `step` nearest to the value, written without rounding noise.
export function decimal(value, step) {
  const places = Math.min(20, Math.max(0, -Math.floor(Math.log10(step) + 1e-9)));
  const text = (Math.round(value / step) * step).toFixed(places);
  const short = places ? text.replace(/\.?0+$/, "") : text;
  return short === "-0" ? "0" : short;
}
