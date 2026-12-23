from error_utils import translate_message
from formatting import pretty_math_str
from parser_utils import parse_input_to_solving, x_sym
from symbolic_methods import compute_general_integral, indefinite_integral, real_antiderivative

from solving.integrals.integrals import Integral
from solving.simplify.simplify import simplify

STEPS_UNAVAILABLE_MESSAGE = "Antiderivative not found, N/A"
DIVERGENT_MESSAGE = "The integral diverges on this interval, so it has no value."
DISCONTINUOUS_MESSAGE = (
    "The antiderivative found is not continuous on this interval, so F(b) - F(a) "
    "does not give the integral; no steps are shown."
)


def convergence_report(func_str, lower_text, upper_text, timeout=4):
    result = compute_general_integral(func_str, lower_text, upper_text, timeout=timeout)
    if result["type"] == "exact":
        status = "convergent"
        summary = f"Convergent. Exact value: {pretty_math_str(result['expr'])}"
    elif result["type"] == "divergent":
        status = "divergent"
        summary = f"Divergent. Solving returned: {pretty_math_str(result['expr'])}"
    else:
        status = "unknown"
        summary = "Unable to decide convergence symbolically."
    return {
        "status": status,
        "summary": summary,
        "raw": result.get("expr"),
    }


def build_steps_for_record(record, table=None):
    """Plain-text steps for a history record, in the language of ``table``
    (a MESSAGE_TEXT dictionary; None keeps English)."""
    return translate_message(_build_steps(record), table)


def ftc_matches_result(record, difference):
    """False when F(b) - F(a) is not the integral the calculator found.

    An antiderivative with a jump inside the interval gives a wrong difference:
    for 1/(2 + cos x) on [0, 2π] it gives 0, while the integral is 2π/√3.
    """
    expected = record.get("numeric_value")
    if expected is None:
        return True
    try:
        value = complex(difference.evalf())
    except (TypeError, ValueError):
        return False
    if abs(value.imag) > 1e-9 * max(1.0, abs(value.real)):
        return False
    return abs(value.real - float(expected)) <= 1e-6 * max(1.0, abs(float(expected)))


def _build_steps(record):
    if not record:
        return "No calculation result is available. Run a calculation first."

    if record.get("raw_type") == "recognized":
        from result_presenter import build_symbolic_steps
        from teaching_steps import describe_teaching_steps

        from locales.en import UI

        # A derivation can prove what the digits suggested.
        proof = describe_teaching_steps(build_symbolic_steps(record), UI)
        note = f"{record['raw']}\n{UI['recognized_note']}"
        return "\n\n".join([*proof, note])
    if record.get("substitution"):
        text = record["substitution"]["text"]
        if record["substitution"].get("expansion"):
            text = (
                text.rsplit(" = ", 1)[0]
                + "\n"
                + record["substitution"]["expansion"]["text"]
                + "\n"
                + str(record["raw"])
            )
        if record["type"] == "indefinite":
            text += f" + C\n{record['raw']} + C"
        return text
    record_type = record.get("type", "")
    if record_type in ("definite", "indefinite", "improper"):
        from result_presenter import build_symbolic_steps
        from teaching_steps import describe_teaching_steps

        from locales.en import UI

        lesson = describe_teaching_steps(build_symbolic_steps(record), UI)
        if source := record.get("exact_source"):
            final = f"{record['raw']}\n{UI[f'{source}_note']}"
            return "\n\n".join([*lesson, final])
        explanations = {
            "definite": _definite_steps,
            "indefinite": _indefinite_steps,
            "improper": _improper_steps,
        }
        if record.get("raw_type") == "divergent":
            return "\n\n".join([*lesson, DIVERGENT_MESSAGE])
        if lesson and record_type == "improper":
            return "\n\n".join([*lesson, f"Result = {record['raw']}"])
        explanation = explanations[record_type](record)
        if lesson and explanation in (STEPS_UNAVAILABLE_MESSAGE, DISCONTINUOUS_MESSAGE):
            explanation = f"Result = {record['raw']}"
        return "\n\n".join([*lesson, explanation])
    if record_type == "numerical":
        return _numerical_steps(record)
    if record_type == "comparison":
        return _comparison_steps(record)
    return _generic_steps(record)


def _steps_not_available(record):
    raw_type = str(record.get("raw_type", "")).lower()
    raw = str(record.get("raw", ""))
    display = str(record.get("display", ""))
    combined = f"{raw} {display}".lower()
    return raw_type == "unevaluated" or "integral(" in raw.lower() or "no closed-form" in combined


def _definite_steps(record):
    if str(record.get("raw_type", "")).lower() == "divergent":
        return DIVERGENT_MESSAGE
    if _steps_not_available(record):
        return STEPS_UNAVAILABLE_MESSAGE
    func = record.get("resolved_func") or record.get("func", "")
    lower = record.get("lower", "")
    upper = record.get("upper", "")
    lines = [
        "Definite Integral Steps",
        f"1. Function: f(x) = {record.get('shown_func') or record.get('func')}",
        f"2. Interval: [{lower}, {upper}]",
    ]
    try:
        lower_expr = parse_input_to_solving(str(lower))
        upper_expr = parse_input_to_solving(str(upper))
        shown, antiderivative = real_antiderivative(func, lower_expr, upper_expr)
        if isinstance(antiderivative, Integral) or antiderivative.has(Integral):
            return STEPS_UNAVAILABLE_MESSAGE
        upper_value = simplify(antiderivative.subs(x_sym, upper_expr))
        lower_value = simplify(antiderivative.subs(x_sym, lower_expr))
        result = simplify(upper_value - lower_value)
        if not ftc_matches_result(record, result):
            return DISCONTINUOUS_MESSAGE
        lines.extend(
            [
                f"3. Antiderivative: F(x) = {pretty_math_str(shown)}",
                f"4. Substitute upper limit: F({upper}) = {pretty_math_str(upper_value)}",
                f"5. Substitute lower limit: F({lower}) = {pretty_math_str(lower_value)}",
                f"6. Difference: F({upper}) - F({lower}) = {pretty_math_str(result)}",
            ]
        )
    except Exception:
        return STEPS_UNAVAILABLE_MESSAGE
    lines.append(f"Final displayed result: {record.get('raw', record.get('display', ''))}")
    return "\n".join(lines)


def _indefinite_steps(record):
    if _steps_not_available(record):
        return STEPS_UNAVAILABLE_MESSAGE
    func = record.get("resolved_func") or record.get("func", "")
    lines = [
        "Indefinite Integral Steps",
        f"1. Function: f(x) = {record.get('shown_func') or record.get('func')}",
    ]
    try:
        antiderivative = indefinite_integral(func)
        if isinstance(antiderivative, Integral) or antiderivative.has(Integral):
            return STEPS_UNAVAILABLE_MESSAGE
        lines.append(f"2. Antiderivative: F(x) = {pretty_math_str(antiderivative)} + C")
    except Exception:
        return STEPS_UNAVAILABLE_MESSAGE
    return "\n".join(lines)


def _numerical_steps(record):
    lines = [
        "Numerical Integration Summary",
        f"1. Function: f(x) = {record.get('shown_func') or record.get('func')}",
        f"2. Interval: [{record.get('lower')}, {record.get('upper')}]",
        f"3. Method: {record.get('method')}",
        f"4. Approximation: {record.get('raw')}",
    ]
    if record.get("error") is not None:
        lines.append(f"5. Error estimate: {record['error']}")
    if record.get("segments"):
        lines.append(f"6. Segments used: {len(record['segments'])}")
    return "\n".join(lines)


def _improper_steps(record):
    lines = [
        "Improper Integral / Convergence Steps",
        f"1. Function: f(x) = {record.get('shown_func') or record.get('func')}",
        f"2. Interval: [{record.get('lower')}, {record.get('upper')}]",
        "3. Convergence check:",
    ]
    try:
        report = convergence_report(
            record.get("resolved_func") or record.get("func", ""),
            str(record.get("lower", "")),
            str(record.get("upper", "")),
        )
        lines.append(f"   {report['summary']}")
    except Exception as exc:
        lines.append(f"   Unable to build convergence explanation: {exc}")
    lines.append(f"Final displayed result: {record.get('raw', record.get('display', ''))}")
    return "\n".join(lines)


def _comparison_steps(record):
    rows = record.get("raw") or []
    lines = [
        "Numerical Method Comparison Summary",
        f"1. Function: f(x) = {record.get('shown_func') or record.get('func')}",
        f"2. Interval: [{record.get('lower')}, {record.get('upper')}]",
        "3. Method results:",
    ]
    for row in rows:
        lines.append(
            f"   - {row.get('method')}: result={row.get('result')}, "
            f"error={row.get('error')}, status={row.get('status')}"
        )
    return "\n".join(lines)


def _generic_steps(record):
    return "\n".join(
        [
            "Calculation Summary",
            record.get("display", ""),
            f"Raw result: {record.get('raw', '')}",
        ]
    )
