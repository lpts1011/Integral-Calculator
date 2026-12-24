// What stands under an integral, from what the solver knows about it (see
// solver.js): parts {latex}, {number} or {text, bad?}, with action "cancel" or "retry".
import {numberText} from "./number.js";

const DECIMAL = /^-?\d+\.\d+$/;
const INTEGER = /^-?\d+$/;

// "≈ 0.78 (± 3·10⁻¹¹)" as two parts, which fit a narrow bar.
const numberParts = (latex) => {
  const [value, error] = latex.split(" \\quad ");
  return error ? [{latex: value}, {latex: error}] : [{latex: value}];
};

// A number that is replaced many times a second, so it is not set as a formula.
const live = (value) => ({number: `≈ ${numberText(value, 6)}`});

// While something is dragged. null: there is no number to rely on.
export function liveParts(value) {
  return [value === null ? {text: "Let go to calculate."} : live(value)];
}

// `before` is the number from the end of a drag, shown until there is a better one.
export function answerParts(state, labels, before = null) {
  if (!state) return [];
  const {status, estimate, result, error} = state;
  if (status === "failed") return [{text: error, bad: true}];
  if (status === "cancelled") return [{text: "Cancelled.", action: "retry"}];
  if (status !== "done") {
    if (!estimate && before === null) return [{text: "Calculating...", action: "cancel"}];
    return [
      estimate ? numberParts(estimate.model.result.latex)[0] : live(before),
      {text: "Looking for an exact form...", action: "cancel"},
    ];
  }
  const {exact, result: number} = result.model;
  if (state.method) return [...numberParts(number.latex ?? ""), {text: `Method: ${state.method}`}];
  if (number.text_key === "divergent") return [{text: "Divergent", bad: true}];
  const parts = [];
  if (exact.latex) {
    // 5.0 from a function with decimals is no better than 5.
    const plain = DECIMAL.test(exact.latex);
    parts.push({latex: `=${plain ? String(Number(exact.latex)) : exact.latex}`});
    const says = number.latex?.startsWith("\\approx") && !plain && !INTEGER.test(exact.latex);
    if (says) parts.push(...numberParts(number.latex));
  } else {
    if (number.latex) parts.push(...numberParts(number.latex));
    if (exact.text) parts.push({text: exact.text});
    else parts.push({text: labels[exact.text_key === "exact_too_complex" ? exact.text_key : ""]
      || "No exact form was found."});
  }
  if (["recognized_note", "symmetry_note"].includes(exact.note_key)) {
    parts.push({text: labels[exact.note_key]});
  }
  return parts;
}

// The heading of the steps: the integral with its value.
export function titleLatex(line, state) {
  if (state?.status !== "done") return line;
  const {exact, result: number} = state.result.model;
  if (exact.latex) return `${line}=${exact.latex}`;
  return number.latex?.startsWith("\\approx") ? `${line}${numberParts(number.latex)[0].latex}` : line;
}
