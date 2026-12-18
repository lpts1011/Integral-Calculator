"""Which calculation to run and what to record, without any Qt.

The desktop tab and the web page both go through this module, so a given
input takes the same path and gives the same record on either.
"""

from __future__ import annotations

import math
from contextlib import suppress

from formatting import format_result_for_display
from parameter_utils import display_function_with_parameters, resolve_function_text
from parser_utils import (
    evaluate_symbolic_function,
    has_complete_limits,
    parse_input_to_float,
    parse_input_to_solving,
)
from real_roots import real_odd_roots
from symbolic_methods import (
    SymbolicTimeoutError,
    compute_general_integral,
    compute_tab1_result,
    numerical_fallback,
)
from tab2_logic import prepare_tab2_inputs, run_numerical_integration

import calengine as np
from solving import sstr

AUTO_METHOD = "Auto"
# The numerical methods in the method list, after Auto, in the order shown.
NUMERICAL_METHODS = (
    "Adaptive Gauss-Kronrod",
    "Oscillatory Quadrature",
    "Trapezoidal",
    "Simpson",
    "Rectangle",
    "Romberg",
    "Gaussian Quadrature",
    "Simpson 3/8",
    "Adaptive Simpson",
    "Monte Carlo",
)
NO_CLOSED_FORM = "(no closed-form)"
DIVERGENT = "Divergent"


def read_context(func_text: str, params_text: str, lower: str, upper: str) -> dict[str, str]:
    """Strip the four inputs and resolve the parameters into the function."""
    func_text, params_text = func_text.strip(), params_text.strip()
    bounds = None
    if lower.strip() and upper.strip():
        with suppress(ValueError):
            bounds = parse_input_to_solving(lower), parse_input_to_solving(upper)
    resolved = resolve_function_text(func_text, params_text, bounds)
    return {
        "input_func": func_text,
        "params_text": params_text,
        "resolved_func": _with_real_roots(resolved, bounds),
        # Giac gets the function before the real-root rewrite; it writes odd
        # roots as its own real roots (surd).
        "giac_func": resolved,
        "shown_func": display_function_with_parameters(func_text, params_text),
        "lower": lower.strip(),
        "upper": upper.strip(),
    }


def _with_real_roots(resolved, bounds):
    if bounds is None:
        return resolved
    expr = evaluate_symbolic_function(resolved)
    real = real_odd_roots(expr, *bounds)
    return resolved if real == expr else sstr(real)


def choose_path(method: str, context: dict[str, str]) -> str:
    """Return "numerical", "improper" or "exact" for the chosen method and limits."""
    if method != AUTO_METHOD:
        return "numerical"
    lower, upper = context["lower"], context["upper"]
    if has_complete_limits(lower, upper) and not all(
        np.isfinite(parse_input_to_float(bound)) for bound in (lower, upper)
    ):
        return "improper"
    return "exact"


def exact_attempt(context: dict[str, str], *, timeout: float | None, cancel=None) -> dict:
    """The exact (or improper) attempt. ``timeout=None`` runs it directly, without a process."""
    func, lower, upper = context["resolved_func"], context["lower"], context["upper"]
    if choose_path(AUTO_METHOD, context) == "improper":
        return compute_general_integral(func, lower, upper, timeout=timeout, cancel=cancel)
    return compute_tab1_result(func, lower, upper, timeout=timeout, cancel=cancel)


def numerical_fallback_result(context: dict[str, str], path: str, *, cancel=None) -> dict:
    """The result to show when no exact form was found in time."""
    func, lower, upper = context["resolved_func"], context["lower"], context["upper"]
    value, error = numerical_fallback(func, lower, upper, cancel=cancel)
    return number_result(context, path, value, error)


def number_result(context: dict[str, str], path: str, value: float, error) -> dict:
    """A definite or improper result that holds only its numerical value."""
    lower, upper = context["lower"], context["upper"]
    if path == "improper":
        return {"type": "unevaluated", "expr": None, "numeric": (value, error)}
    return {
        "kind": "definite",
        "lower_text": lower,
        "upper_text": upper,
        "display_str": f"≈ {value:.10g}",
        "raw_result": "",
        "raw_type": "unevaluated",
        "numeric_value": value,
        "numeric_err": error,
    }


def falls_back_on_timeout(path: str, context: dict[str, str]) -> bool:
    """Whether a timed-out exact attempt gives the numerical value (else the timeout error)."""
    return path != "exact" or has_complete_limits(context["lower"], context["upper"])


def finish_exact(path: str, context: dict[str, str], out: dict, *, cancel=None) -> dict:
    """The exact attempt's result, or the numerical value for an improper one left unevaluated."""
    if path == "improper" and out["type"] == "unevaluated":
        return numerical_fallback_result(context, path, cancel=cancel)
    return out


TEACHING_SECONDS = 1.5
QUICK_SYMPY_SECONDS = 1.0
# FriCAS's share of an indefinite calculation; SymPy keeps the rest of its time.
INDEFINITE_FRICAS_SECONDS = 4.0


def _derive_lesson(func_text: str):
    """``(antiderivative text, steps)`` from the teaching rules, or None (runs in the worker)."""
    from parser_utils import evaluate_symbolic_function, x_sym
    from teaching_steps import derive_antiderivative

    lesson = derive_antiderivative(evaluate_symbolic_function(func_text), x_sym)
    if lesson is None:
        return None
    candidate, steps = lesson
    return sstr(candidate), steps


def _parse_answer(text: str):
    """An engine's answer text; unlike user input it may name special functions."""
    from solving.parsing.solving_parser import parse_expr

    return parse_expr(text)


def _real_branch_ok(func_text: str, form_text: str) -> bool:
    """Whether an antiderivative is right where the app reads odd roots as real roots.

    Anything that cannot be checked counts as not verified, never as an error.
    """
    from answer_checks import CHECK_RANGE, antiderivative_matches
    from parser_utils import evaluate_symbolic_function, x_sym

    from solving import Pow, oo

    try:
        expr = evaluate_symbolic_function(func_text)
        odd_root = any(
            p.base.has(x_sym) and p.exp.is_Rational and p.exp.q > 1 and p.exp.q % 2
            for p in expr.atoms(Pow)
        )
        # With every odd-root base positive, e.g. (x^2 + 1)^(1/3), both readings agree.
        if not odd_root or real_odd_roots(expr, -oo, oo) == expr:
            return True
        form = _parse_answer(form_text)
        return antiderivative_matches(expr, real_odd_roots(form, *CHECK_RANGE))
    except Exception:
        return False


def _exact(out: dict | None, func: str) -> bool:
    return bool(out) and out.get("raw_type") == "exact" and _real_branch_ok(func, out["raw_result"])


def _indefinite_result(context: dict[str, str], *, timeout: float | None, cancel=None) -> dict:
    """Option B: teaching rules, a quick SymPy try, FriCAS, full SymPy, then Giac.

    Every exact answer must be right on the real branch when the integrand has
    an odd root, whichever engine found it.
    """
    from formatting import pretty_math_str
    from integration_engine import CalculationCancelled
    from symbolic_service import run_isolated

    func = context["resolved_func"]
    try:
        if timeout is None:
            lesson = _derive_lesson(func)
        else:
            lesson = run_isolated(_derive_lesson, (func,), TEACHING_SECONDS, cancel)
    except CalculationCancelled:
        raise
    except Exception:
        lesson = None
    if lesson is not None and _real_branch_ok(func, lesson[0]):
        text, steps = lesson
        return {
            "kind": "indefinite",
            "shown_func": func,
            "display_str": pretty_math_str(_parse_answer(text)),
            "raw_result": text,
            "raw_type": "exact",
            "numeric_value": None,
            "closed_form": True,
            "teaching_steps": steps,
        }
    unevaluated = {
        "kind": "indefinite",
        "shown_func": func,
        "display_str": "(no closed-form)",
        "raw_result": "",
        "raw_type": "unevaluated",
        "numeric_value": None,
        "closed_form": False,
    }
    timeout_error = None
    quick = None
    try:
        quick = exact_attempt(
            context, timeout=None if timeout is None else QUICK_SYMPY_SECONDS, cancel=cancel
        )
    except SymbolicTimeoutError as exc:
        timeout_error = exc
    if _exact(quick, func):
        return quick
    from fricas_engine import fricas_integrate

    form = fricas_integrate(context, cancel, timeout=INDEFINITE_FRICAS_SECONDS)
    if form and _real_branch_ok(func, form):
        return _with_external_answer("exact", unevaluated, form, "fricas")
    if timeout_error is not None and timeout is not None:
        # SymPy keeps the time it had before FriCAS was asked: a slow FriCAS,
        # as in the first minutes after an install, must not cost an answer.
        try:
            quick = exact_attempt(context, timeout=timeout - QUICK_SYMPY_SECONDS, cancel=cancel)
            timeout_error = None
        except SymbolicTimeoutError as exc:
            timeout_error = exc
        if _exact(quick, func):
            return quick
    from giac_engine import giac_integrate

    form = giac_integrate(context, cancel)
    if form and _real_branch_ok(func, form):
        return _with_external_answer("exact", unevaluated, form, "giac")
    if timeout_error is not None:
        raise timeout_error
    if quick and quick.get("raw_type") == "unevaluated":
        return quick
    return unevaluated


def has_rational_pole(context):
    """After cancellation every real denominator zero is a nonintegrable pole."""
    if not context.get("lower") or not context.get("upper"):
        return False
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym

    from solving import cancel
    from solving.polys.polyerrors import BasePolynomialError

    try:
        expr = evaluate_symbolic_function(context["resolved_func"])
        from solving import Pow

        if any(power.exp.is_Integer and abs(power.exp) > 32 for power in expr.atoms(Pow)):
            return False
        if (
            expr.count_ops() > 80
            or not expr.is_rational_function(x_sym)
            or not expr.as_numer_denom()[1].has(x_sym)
        ):
            return False
        denominator = expr.as_numer_denom()[1].as_poly(x_sym)
        if denominator is None or denominator.degree() > 32:
            return False
        reduced = cancel(expr).as_numer_denom()[1].as_poly(x_sym)
        if (
            reduced is None
            or not reduced.degree()
            or not (reduced.domain.is_ZZ or reduced.domain.is_QQ)
        ):
            return False
        a, b = sorted(parse_input_to_solving(context[key]) for key in ("lower", "upper"))
        return a != b and bool(reduced.count_roots(a, b))
    except (BasePolynomialError, ValueError, TypeError, NotImplementedError):
        return False


def divergent_result(path, context) -> dict:
    if path == "improper":
        return {"type": "divergent", "expr": None, "numeric": None}
    return {
        "kind": "definite",
        "lower_text": context["lower"],
        "upper_text": context["upper"],
        "display_str": DIVERGENT,
        "raw_result": "",
        "raw_type": "divergent",
        "numeric_value": None,
        "numeric_err": None,
    }


def zero_by_symmetry(path, context) -> dict:
    """An odd integrand on a symmetric interval, with every part convergent: exactly 0."""
    return {
        "kind": "definite",
        "lower_text": context["lower"],
        "upper_text": context["upper"],
        "display_str": "0",
        "raw_result": "0",
        "raw_type": "exact",
        "numeric_value": 0.0,
        "numeric_err": 0.0,
        "by_symmetry": True,
    }


def analysis_decision(path, context, analysis) -> dict | None:
    """The result the analysis alone decides: a pole in the interval, or odd symmetry."""
    if path not in ("exact", "improper") or not context["lower"]:
        return None
    if analysis is None:
        # Without a report (it ran out of time), poles of rational functions are still found.
        return divergent_result(path, context) if has_rational_pole(context) else None
    if analysis.get("pole_inside"):
        return divergent_result(path, context)
    if analysis.get("zero_by_symmetry") and path == "exact":
        return zero_by_symmetry(path, context)
    return None


def auto_result(path: str, context: dict[str, str], *, timeout: float | None, cancel=None) -> dict:
    """The analysis, then the exact attempt, then the numerical value when it times out or finds no form."""
    import integral_analysis

    analysis = integral_analysis.analyze(context, cancel=cancel)
    result = analysis_decision(path, context, analysis)
    if result is None:
        result = _auto_result(path, context, timeout=timeout, cancel=cancel)
    if analysis is not None:
        result = {**result, "analysis": analysis}
    return result


def _auto_result(path: str, context: dict[str, str], *, timeout: float | None, cancel=None) -> dict:
    if path == "exact" and not context["lower"]:
        return _indefinite_result(context, timeout=timeout, cancel=cancel)
    timeout_error = None
    try:
        out = exact_attempt(context, timeout=timeout, cancel=cancel)
    except SymbolicTimeoutError as exc:
        if falls_back_on_timeout(path, context):
            result = numerical_fallback_result(context, path, cancel=cancel)
        else:
            timeout_error = exc
            result = {"kind": "indefinite", "raw_type": "unevaluated"}
    else:
        result = finish_exact(path, context, out, cancel=cancel)
    if result.get("raw_type", result.get("type")) != "unevaluated":
        return result
    from giac_engine import giac_integrate

    # FriCAS is not asked here: it runs beside the calculation and its value
    # goes to the FriCAS verification box (fricas_check), so this never waits.
    form = giac_integrate(context, cancel)
    if form and _matches_the_number(path, result, form):
        return _with_external_answer(path, result, form, "giac")
    if timeout_error is not None:
        raise timeout_error
    if not context["lower"]:
        return result
    from value_recognition import recognize_value

    value = result["numeric"][0] if path == "improper" else result["numeric_value"]
    form = recognize_value(context, value, cancel)
    if form:
        result = {**result, "recognized": form}
    return result


def _matches_the_number(path: str, result: dict, form: str) -> bool:
    """Whether a definite external value agrees with the converged numerical value.

    The numerical result is calculated independently of the external engine.
    """
    if result.get("kind") == "indefinite":
        return True
    number = result["numeric"][0] if path == "improper" else result.get("numeric_value")
    if number is None:
        return False
    from symbolic_methods import _agree

    from solving.parsing.solving_parser import parse_expr

    try:
        value = complex(parse_expr(form).evalf(30))
    except (TypeError, ValueError):
        return False
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return False
    return _agree(value.real, float(number))


def _with_external_answer(path: str, result: dict, form: str, source: str) -> dict:
    """The unevaluated result, completed with a checked external exact form."""
    from solving.parsing.solving_parser import parse_expr

    expr = parse_expr(form)
    if path == "improper":
        return {**result, "type": "exact", "expr": expr, "exact_source": source}
    if result.get("kind") == "indefinite":
        from formatting import pretty_math_str

        return {
            **result,
            "raw_result": form,
            "raw_type": "exact",
            "closed_form": True,
            "display_str": pretty_math_str(expr),
            "exact_source": source,
        }
    display = format_result_for_display(expr)["display"]
    return {
        **result,
        "raw_result": form,
        "raw_type": "exact",
        "display_str": display,
        "exact_source": source,
    }


def run_numerical(method: str, context: dict[str, str], *, cancel=None, delta_text="") -> tuple:
    """Run a numerical method; return ``(inputs, (value, error, segments))``.

    ``delta_text`` is complex mode's step size Δx; empty keeps the method's default.
    """
    inputs = prepare_tab2_inputs(
        context["resolved_func"],
        method,
        context["lower"],
        context["upper"],
        delta_text,
        shown_func=context["shown_func"],
        input_func=context["input_func"],
        params_text=context["params_text"],
        options={"cancel": cancel},
    )
    return inputs, run_numerical_integration(inputs)


def _base(context: dict[str, str]) -> dict[str, object]:
    return {
        "func": context["input_func"],
        "params": context["params_text"],
        "shown_func": context["shown_func"],
        "resolved_func": context["resolved_func"],
    }


def build_record(path: str, result, context: dict[str, str]) -> dict[str, object]:
    """The history record for a result, plus ``display_value``, the text after "="."""
    if path == "numerical":
        return _numerical_record(result)
    if path == "improper":
        record = _improper_record(result, context)
    else:
        record = _exact_record(result, context)
    if source := result.get("exact_source"):
        raw = result.get("raw_result", result.get("expr"))
        record.update(raw_type="exact", raw=str(raw), exact_source=source)
    elif result.get("recognized"):
        record.update(raw_type="recognized", raw=result["recognized"])
    elif result.get("teaching_steps"):
        record["teaching_steps"] = result["teaching_steps"]
    elif result.get("substitution"):
        record["substitution"] = result["substitution"]
    # Complex mode: which engine was asked, and its check or why it gave nothing.
    for key in (
        "engine",
        "engine_check",
        "engine_failure",
        "analysis",
        "by_symmetry",
        "decided_by",
    ):
        if key in result:
            record[key] = result[key]
    return record


def _exact_record(result: dict, context: dict[str, str]) -> dict[str, object]:
    record = _base(context)
    record["raw"] = result["raw_result"]
    record["raw_type"] = str(result["raw_type"])
    if result["kind"] == "definite":
        display = result["display_str"]
        if result["raw_type"] == "divergent":
            display = DIVERGENT
        record.update(
            type="definite",
            lower=result["lower_text"],
            upper=result["upper_text"],
            numeric_value=result["numeric_value"],
            error=result["numeric_err"],
            antiderivative=result.get("antiderivative"),
            display_value=display,
        )
        return record
    record.update(
        type="indefinite",
        numeric_value=None,
        display_value=f"{result['raw_result']} + C" if result["closed_form"] else NO_CLOSED_FORM,
    )
    return record


def _improper_record(out: dict, context: dict[str, str]) -> dict[str, object]:
    value, error = out.get("numeric") or (None, None)
    if out["type"] == "exact":
        display = format_result_for_display(out["expr"])["display"]
    elif value is not None:
        display = f"≈ {value:.10g}"
    else:
        display = DIVERGENT if out["type"] == "divergent" else NO_CLOSED_FORM
    record = _base(context)
    record.update(
        type="improper",
        raw=out.get("expr") if value is None else "",
        raw_type=out["type"],
        lower=context["lower"],
        upper=context["upper"],
        numeric_value=value,
        error=error,
        display_value=display,
    )
    return record


def _numerical_record(result) -> dict[str, object]:
    inputs, (value, error_estimate, segments) = result
    diagnostics = dict(segments[0].get("diagnostics", {})) if segments else {}
    if segments:
        parts = [part.get("diagnostics", {}) for part in segments]
        diagnostics["evaluations"] = sum(part.get("evaluations", 0) for part in parts)
        diagnostics["status"] = (
            "converged"
            if all(part.get("status") == "converged" for part in parts)
            else "tolerance_not_met"
        )
    display = f"≈ {float(value):.12g}"
    if error_estimate is not None:
        display += f" (±{error_estimate:.1e})"
    return {
        "type": "numerical",
        "func": inputs.input_func,
        "params": inputs.params_text,
        "shown_func": inputs.shown_func,
        "resolved_func": inputs.func_str,
        "raw": value,
        "lower": inputs.lower_text,
        "upper": inputs.upper_text,
        "method": inputs.integration_method,
        "error": error_estimate,
        "diagnostics": diagnostics,
        "segments": segments,
        "display_value": display,
    }


def plot_request(path: str, result, context: dict[str, str]):
    """``(function, lower, upper, split points)`` for the graph, or None to clear it."""
    if path == "numerical":
        inputs, (_value, _error, segments) = result
        points = [segment["upper"] for segment in segments[:-1]]
        return inputs.func_str, float(inputs.lower), float(inputs.upper), points
    if path == "exact":
        if result["kind"] != "definite":
            return None
        lower, upper = result["lower_text"], result["upper_text"]
    else:
        lower, upper = context["lower"], context["upper"]
    try:
        return (
            context["resolved_func"],
            parse_input_to_float(lower),
            parse_input_to_float(upper),
            None,
        )
    except Exception:
        return None
