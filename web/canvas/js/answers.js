// What stands under an integral, from what the solver knows about it (see
// solver.js): parts {latex}, {number} or {text, bad?}, with action "cancel" or "retry".
import {numberText} from "./number.js";

const DECIMAL = /^-?\d+\.\d+$/;
const INTEGER = /^-?\d+$/;
// "≈ 0.333", or "= 0.25" where the decimal is the value itself.
const NUMBER = /^(\\approx|=) /;

// The number in "\approx 3.14 \cdot 10^{-9} \quad (\pm ...)", or NaN.
export function numberOf(latex) {
  const found = /^(?:\\approx|=) (-?[\d.]+)(?: \\cdot 10\^\{(-?\d+)\})?(?: |$)/.exec(latex ?? "");
  return found ? Number(`${found[1]}e${found[2] ?? 0}`) : NaN;
}

// "≈ 0.78 (± 3·10⁻¹¹)" as two parts, which fit a narrow bar.
const numberParts = (latex) => {
  // 1.35e-13 as a power of ten.
  const [value, error] = latex.replace(/e([-+]?)0*(\d+)/g, (_, sign, power) =>
    ` \\cdot 10^{${sign === "-" ? "-" : ""}${power}}`).split(" \\quad ");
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
  const divergent = number.text_key === "divergent";
  const filled = state.fricas?.fills;
  const parts = [];
  if (divergent) {
    parts.push({text: "Divergent", bad: true});
    const principal = result.model.principal_value;
    if (principal) {
      const relation = principal.latex.startsWith("\\approx") ? "" : "=";
      parts.push({latex: `\\mathrm{p.v.}${relation}${principal.latex}`},
        {text: say(labels, principal.note_key) || "Cauchy principal value"});
    }
  } else if (exact.latex) {
    // 5.0 from a function with decimals is no better than 5.
    const plain = DECIMAL.test(exact.latex);
    parts.push({latex: `=${plain ? String(Number(exact.latex)) : exact.latex}`});
    const says = NUMBER.test(number.latex) && !plain && !INTEGER.test(exact.latex);
    if (says) parts.push(...numberParts(number.latex));
  } else {
    // FriCAS may have found the exact form that the others missed.
    if (filled) parts.push({latex: `=${state.fricas.latex}`});
    if (number.latex) parts.push(...numberParts(number.latex));
    if (exact.text) parts.push({text: exact.text});
    else if (!filled) {
      const key = exact.text_key === "not_available" ? "" : exact.text_key;
      parts.push({text: say(labels, key, exact.engine) || "No exact form was found."});
    }
  }
  // With a divergent integral the note stands beside that word.
  const noted = exact.note_key ? exact : number;
  const note = say(labels, noted.note_key, noted.engine);
  if (note) parts.push({text: note, bad: noted.note_class === "warning"});
  // What Si or erf in the answer means.
  if (!divergent) for (const key of exact.explained ?? []) parts.push({text: say(labels, key)});
  parts.push(...(filled ? [{text: say(labels, "fricas_note")}] : fricasParts(state.fricas, labels)));
  return parts;
}

// The engine's text for a key, with the name of the engine it speaks of.
const say = (labels, key, engine = "") => (labels[key] ?? "").replace("{engine}", engine);

// Whether FriCAS, asked on its own, agrees.
function fricasParts(check, labels) {
  if (!check) return [];
  const key = {
    checking: "fricas_checking", no_form: "fricas_no_form", timeout: "fricas_timeout",
    no_finite: "fricas_no_finite",
  }[check.state] ?? `fricas_${check.state}`;
  const bad = ["differs", "says_diverges"].includes(check.state);
  const parts = [{text: say(labels, key), bad}];
  if (["found", "differs"].includes(check.state) && check.latex) parts.push({latex: check.latex});
  if (check.fricas_value) {
    parts.push({text: `FriCAS: ${check.fricas_value}, shown above: ${check.shown_value}`, bad: true});
  }
  return parts;
}

// What can be copied from a solved integral: {answer, latex, number}, each only if
// there is one. `answer` is plain text, as other programs read it: exp(x)*sin(x)/2.
export function copyTexts(state) {
  if (state?.status !== "done") return {};
  const {plain, model: {exact, result}} = state.result;
  const found = {};
  if (state.fricas?.fills) {
    Object.assign(found, {answer: state.fricas.text, latex: state.fricas.latex});
  } else if (exact.latex) Object.assign(found, {answer: plain, latex: exact.latex});
  if (NUMBER.test(result.latex)) {
    const [{latex}] = numberParts(result.latex);
    // -1.35 \cdot 10^{-13} as -1.35e-13.
    found.number = latex.replace(NUMBER, "").replace(/\s*\\cdot 10\^\{(-?\d+)\}/, "e$1").trim();
  }
  if (found.number === found.latex) delete found.number;
  return Object.fromEntries(Object.entries(found).filter(([, text]) => text));
}

// The heading of the steps: the integral with its value.
export function titleLatex(line, state) {
  if (state?.status !== "done") return line;
  const {exact, result: number} = state.result.model;
  if (state.fricas?.fills) return `${line}=${state.fricas.latex}`;
  if (exact.latex) return `${line}=${exact.latex}`;
  return NUMBER.test(number.latex) ? `${line}${numberParts(number.latex)[0].latex}` : line;
}
