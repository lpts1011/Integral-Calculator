"""Build rendered result summaries and symbolic integration steps."""

from __future__ import annotations

import math
from typing import Any

from formatting import display_number, is_complicated
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from real_roots import power_form
from symbolic_methods import indefinite_integral, real_antiderivative

from solving.core.numbers import Float, oo
from solving.integrals.integrals import Integral
from solving.parsing.solving_parser import parse_expr
from solving.printing.latex import latex
from solving.simplify.simplify import simplify

SYMBOLIC_RECORD_TYPES = {
    "definite",
    "indefinite",
    "improper",
}


def _is_unavailable(record: dict[str, Any]) -> bool:
    raw_type = str(record.get("raw_type", "")).lower()
    combined = f"{record.get('raw', '')} {record.get('display', '')}".lower()
    return (
        raw_type in ("unevaluated", "divergent")
        or "integral(" in str(record.get("raw", "")).lower()
        or "no closed-form" in combined
        or "divergent" in combined
    )


def _parse_expression(value: Any):
    if hasattr(value, "free_symbols") and hasattr(value, "evalf"):
        return value
    text = str(value).strip()
    if not text:
        raise ValueError("Empty expression")
    text = text.replace("π", "pi").replace("∞", "oo")
    if text.endswith("+ C"):
        text = text[:-3].rstrip()
    try:
        return evaluate_symbolic_function(text)
    except Exception:
        # Results the calculator produced may use special functions such as
        # fresnels or gamma, which the input parser deliberately rejects.
        return parse_expr(text)


def _numeric_value(record: dict[str, Any]) -> float | Float | None:
    record_type = str(record.get("type", ""))
    # A divergent record may retain an Integral for diagnostics. Evaluating
    # it again can produce a huge, spurious finite estimate.
    if record_type in ("indefinite", "comparison") or record.get("raw_type") == "divergent":
        return None

    candidates = [record.get("numeric_value")]
    if record_type in ("numerical", "improper", "definite"):
        candidates.append(record.get("raw"))

    for candidate in candidates:
        if candidate is None:
            continue
        try:
            if hasattr(candidate, "evalf"):
                number = display_number(candidate)
            elif isinstance(candidate, (int, float)):
                number = float(candidate)
            else:
                number = display_number(_parse_expression(candidate))
            if isinstance(number, Float) or math.isfinite(number):
                return number
        except Exception:
            continue
    return None


def _number_latex(value: float | Float) -> str:
    if isinstance(value, Float):
        return rf"\approx {latex(value.evalf(12))}"
    return rf"\approx {value:.12g}"


def build_result_summary(record: dict[str, Any] | None) -> dict[str, Any]:
    """Return a cheap, serializable summary for the result workspace."""
    if not record:
        return {
            "has_result": False,
            "exact": {"text_key": "no_result"},
            "result": {"text_key": "no_result"},
            "elapsed": None,
            "steps": [],
            "steps_state": "hidden",
        }

    record_type = str(record.get("type", ""))
    unavailable = _is_unavailable(record)
    exact: dict[str, str]
    result: dict[str, str]
    numeric = _numeric_value(record)

    if record_type in ("numerical", "comparison") or unavailable:
        exact = {"text_key": "not_available"}
    else:
        try:
            exact_expr = _parse_expression(record.get("raw"))
            if (
                record.get("raw_type") != "recognized"
                and numeric is not None
                and is_complicated(exact_expr)
            ):
                exact = {"text_key": "exact_too_complex"}
            else:
                exact_latex = latex(exact_expr)
                if record_type == "indefinite":
                    exact_latex += r" + C"
                exact = {"latex": exact_latex}
        except Exception:
            exact = {"text": str(record.get("raw") or record.get("display", ""))}

    if record.get("raw_type") == "recognized":
        exact["note_key"] = "recognized_note"
    elif (source := record.get("exact_source")) in ("giac", "fricas"):
        exact["note_key"] = f"{source}_note"

    if numeric is not None:
        result = {"latex": _number_latex(numeric)}
        estimate = record.get("error")
        if estimate is not None and math.isfinite(float(estimate)):
            result["latex"] += rf" \quad (\pm {float(estimate):.3g})"
        diagnostics = record.get("diagnostics") or {}
        if diagnostics:
            result["detail"] = (
                f"{diagnostics.get('method', record.get('method', ''))}; "
                f"{diagnostics.get('status', 'unknown')}; "
                f"{diagnostics.get('evaluations', 0)} evaluations; "
                f"{diagnostics.get('error_kind', 'estimated error')}"
            )
    elif record_type == "indefinite" and "latex" in exact:
        result = {"latex": rf"F(x) = {exact['latex']}"}
    elif record_type == "comparison":
        result = {"text_key": "comparison_complete"}
    elif record.get("raw_type") == "divergent":
        result = {"text_key": "divergent"}
    elif unavailable:
        result = {"text_key": "not_available"}
    else:
        result = dict(exact)

    elapsed = record.get("elapsed")
    try:
        elapsed = float(elapsed) if elapsed is not None else None
    except (TypeError, ValueError):
        elapsed = None

    return {
        "has_result": True,
        "exact": exact,
        "result": result,
        "elapsed": elapsed,
        "steps": [],
        "steps_state": "loading" if supports_symbolic_steps(record) else "hidden",
    }


def supports_symbolic_steps(record: dict[str, Any] | None) -> bool:
    if not record or str(record.get("type", "")) not in SYMBOLIC_RECORD_TYPES:
        return False
    return not _is_unavailable(record)


def _step(key: str, formula: str, detail_key: str | None = None) -> dict[str, str]:
    item = {"key": key, "latex": formula}
    if detail_key:
        item["detail_key"] = detail_key
    return item


def _definite_steps(record: dict[str, Any]) -> list[dict[str, str]]:
    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    if record.get("antiderivative"):
        shown = antiderivative = evaluate_symbolic_function(record["antiderivative"])
    else:
        shown, antiderivative = real_antiderivative(str(func), lower, upper)
    if isinstance(antiderivative, Integral) or antiderivative.has(Integral):
        return []

    teaching = []
    from teaching_steps import derive_antiderivative

    lesson = derive_antiderivative(power_form(expr), x_sym)
    if lesson is not None:
        candidate, rules = lesson
        # Use the displayed primitive for the bounds. Only show rules for an
        # equivalent primitive so branch corrections or jumps are preserved.
        if simplify(candidate - shown) == 0:
            teaching = rules
    upper_value = simplify(antiderivative.subs(x_sym, upper))
    lower_value = simplify(antiderivative.subs(x_sym, lower))
    result = simplify(upper_value - lower_value)
    from step_explainer import ftc_matches_result

    if not ftc_matches_result(record, result):
        return []  # The antiderivative jumps inside the interval.
    return [
        _step(
            "step_setup",
            rf"\int_{{{latex(lower)}}}^{{{latex(upper)}}} {latex(power_form(expr))}\,dx",
        ),
        *teaching,
        _step("step_antiderivative", rf"F(x) = {latex(shown)}"),
        _step(
            "step_bounds",
            rf"F\!\left({latex(upper)}\right)-F\!\left({latex(lower)}\right)",
            "fundamental_theorem",
        ),
        _step(
            "step_substitute",
            rf"{latex(upper_value)}-\left({latex(lower_value)}\right)",
        ),
        _step("step_simplify", rf"= {latex(result)}"),
    ]


def _indefinite_steps(record: dict[str, Any]) -> list[dict[str, str]]:
    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    antiderivative = (
        _parse_expression(record["raw"]) if record.get("raw") else indefinite_integral(str(func))
    )
    if isinstance(antiderivative, Integral) or antiderivative.has(Integral):
        return []
    from teaching_steps import derive_antiderivative

    lesson = derive_antiderivative(expr, x_sym)
    teaching = []
    if lesson is not None and simplify(lesson[0] - antiderivative) == 0:
        teaching = lesson[1]
    verification = simplify(antiderivative.diff(x_sym) - expr)
    return [
        _step("step_setup", rf"\int {latex(expr)}\,dx"),
        *teaching,
        _step("step_antiderivative", rf"F(x) = {latex(antiderivative)} + C"),
        _step(
            "step_verify",
            rf"\frac{{d}}{{dx}}\left({latex(antiderivative)}\right)-{latex(expr)}={latex(verification)}",
        ),
    ]


def _improper_steps(record: dict[str, Any]) -> list[dict[str, str]]:
    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    result = _parse_expression(record.get("raw"))
    return [
        _step("step_setup", rf"\int_{{{latex(lower)}}}^{{{latex(upper)}}} {latex(expr)}\,dx"),
        _step("step_improper_limit", _improper_limit_latex(expr, lower, upper)),
        _step("step_simplify", rf"= {latex(result)}"),
    ]


def _improper_limit_latex(expr, lower, upper) -> str:
    """Write each infinite limit as a limit, whichever end and sign it has."""
    integrand = latex(expr)
    lower_infinite, upper_infinite = lower in (oo, -oo), upper in (oo, -oo)
    if lower_infinite and upper_infinite:
        return (
            rf"\lim_{{a\to{latex(lower)}}}\int_a^0 {integrand}\,dx"
            rf"+\lim_{{b\to{latex(upper)}}}\int_0^b {integrand}\,dx"
        )
    if lower_infinite:
        return rf"\lim_{{a\to{latex(lower)}}}\int_a^{{{latex(upper)}}} {integrand}\,dx"
    return rf"\lim_{{b\to{latex(upper)}}}\int_{{{latex(lower)}}}^b {integrand}\,dx"


def build_symbolic_steps(record: dict[str, Any]) -> list[dict[str, str]]:
    """Build human-readable formulas for records with a symbolic result."""
    if not supports_symbolic_steps(record):
        return []
    record_type = str(record.get("type", ""))
    try:
        if record.get("raw_type") == "recognized":
            return [
                _step("step_recognized", latex(_parse_expression(record["raw"])), "recognized_note")
            ]
        if (source := record.get("exact_source")) in ("giac", "fricas"):
            return [
                _step(f"step_{source}", latex(_parse_expression(record["raw"])), f"{source}_note")
            ]
        sub = record.get("substitution")
        if sub:
            steps = [
                _step("step_substitution", sub["change"]),
                _step(
                    "step_transformed",
                    sub["integral"]
                    + "="
                    + sub["value"]
                    + (r" + C" if record_type == "indefinite" else ""),
                ),
            ]
            extra = sub.get("expansion")
            if extra:
                steps[1]["latex"] = sub["integral"]
                steps.append(_step("step_substitution", extra["change"]))
                steps.append(_step("step_simplify", extra["terms"] + "=" + sub["value"]))
            if record_type == "indefinite":
                steps.append(
                    _step("step_simplify", latex(_parse_expression(record["raw"])) + r" + C")
                )
            return steps
        if record_type == "definite":
            return _definite_steps(record)
        if record_type == "indefinite":
            return _indefinite_steps(record)
        if record_type == "improper":
            return _improper_steps(record)
    except Exception:
        return []
    return []


__all__ = [
    "build_result_summary",
    "build_symbolic_steps",
    "supports_symbolic_steps",
]
