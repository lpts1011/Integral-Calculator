"""Complex mode's Symbolic tab: run exactly the engine the user chose, without Qt.

Auto (simple mode) tries several engines and falls back to a numerical value.
Here only the chosen engine answers. Its answer is still checked the way Auto
checks answers, but a failed check is reported beside the answer instead of
discarding it, because the user asked for this engine. Results have the shapes
``calculation.auto_result`` returns, plus ``engine`` and either
``engine_check`` ("passed", "failed" or "unchecked") or ``engine_failure``
("no_form", "not_covered", "timeout" or "unavailable").
"""

from __future__ import annotations

import math
import time
from contextlib import suppress

import calculation
from fricas_engine import FriCASDiverges
from integration_engine import CalculationCancelled

SYMBOLIC_ENGINES = ("sympy", "rubi", "fricas", "giac")
# What antiderivative_difference returns when F tends to infinity at an end.
DIVERGES = "divergent"
ENGINE_NAMES = {
    "sympy": "SymPy",
    "rubi": "Rubi rules",
    "fricas": "FriCAS",
    "giac": "Giac (KhiCAS)",
}


def engine_available(engine: str) -> bool:
    """SymPy and the Rubi rules are part of the app; Giac and FriCAS need their runtimes."""
    if engine == "fricas":
        import fricas_session

        return fricas_session.fricas_command() is not None
    if engine == "giac":
        import giac_engine

        return giac_engine.giac_available()
    return engine in SYMBOLIC_ENGINES


def engine_result(engine: str, path: str, context: dict[str, str], *, timeout, cancel=None):
    """The chosen engine's answer for ``path`` ("exact" or "improper"), checked."""
    if not engine_available(engine):
        return _failure(engine, path, context, "unavailable")
    try:
        if engine == "sympy":
            result = _sympy_result(path, context, timeout, cancel)
        else:
            form = globals()[_FORMS[engine]](path, context, timeout, cancel)
            result = None if form is None else _from_form(path, context, form)
            if result is not None and engine == "rubi" and not context["lower"]:
                result["teaching_steps"] = form.steps
    except CalculationCancelled:
        raise
    except TimeoutError:
        return _failure(engine, path, context, "timeout")
    except _NoFiniteValue:
        return _failure(engine, path, context, "no_form")
    except (_Diverges, FriCASDiverges):
        result = _divergent(path, context)
        return {**result, "engine": engine, "engine_check": _check(path, context, result, cancel)}
    except Exception:
        if engine == "sympy":
            raise  # SymPy's errors (bad input, divergence) read as they do in Auto.
        return _failure(engine, path, context, "no_form")
    if result is None:
        return _failure(engine, path, context, "not_covered" if engine == "rubi" else "no_form")
    return {**result, "engine": engine, "engine_check": _check(path, context, result, cancel)}


# Each engine's own answer.


def _sympy_result(path, context, timeout, cancel):
    out = calculation.exact_attempt(context, timeout=timeout, cancel=cancel)
    kind = out.get("type") if path == "improper" else out.get("raw_type")
    return out if kind in ("exact", "divergent") else None


class _NoFiniteValue(Exception):
    """The Rubi rules gave F(x), but F has no finite value at an end."""


class _Diverges(Exception):
    """The Rubi rules' F(x) tends to infinity at an end: the integral diverges."""


class _Lesson(str):
    """An antiderivative from the Rubi rules, carrying its derivation."""

    steps: list


def _rubi_form(path, context, timeout, cancel):
    from symbolic_service import run_isolated

    started = time.monotonic()
    # Before the real-root rewrite: the rules see the integrand as typed, and
    # the difference below reads odd roots on the interval's real branch.
    func = context["giac_func"]
    lesson = run_isolated(calculation._derive_lesson, (func,), timeout, cancel)
    if lesson is None:
        return None
    text, steps = lesson
    if not context["lower"]:
        form = _Lesson(text)
        form.steps = steps
        return form
    remaining = timeout - (time.monotonic() - started)
    if remaining <= 0:
        raise TimeoutError("The Rubi rules did not finish in time.")
    args = (text, context["lower"], context["upper"])
    value = run_isolated(antiderivative_difference, args, remaining, cancel)
    if value == DIVERGES:
        raise _Diverges
    if value is None:
        raise _NoFiniteValue
    return value


def _fricas_form(path, context, timeout, cancel):
    from fricas_engine import fricas_antiderivative, fricas_definite

    func = context["resolved_func"]
    if context["lower"]:
        return fricas_definite(func, context["lower"], context["upper"], cancel, timeout)
    return fricas_antiderivative(func, cancel, timeout, checked=False)


def _giac_form(path, context, timeout, cancel):
    from giac_engine import giac_integral
    from symbolic_service import run_isolated

    args = (context["giac_func"], context["lower"], context["upper"], False)
    return run_isolated(giac_integral, args, timeout=timeout, cancel=cancel)


# By name, so tests can replace one engine.
_FORMS = {"rubi": "_rubi_form", "fricas": "_fricas_form", "giac": "_giac_form"}


def antiderivative_difference(form_text: str, lower_text: str, upper_text: str) -> str | None:
    """F(b) - F(a) on the real branch, with one-sided limits at infinite or singular ends.

    DIVERGES when F tends to infinity at an end (but not infinity minus
    infinity), None when an end has no finite real value otherwise. An F that
    jumps inside the interval gives a wrong difference here; the numerical
    check reports it.
    """
    from formatting import tidy_result
    from parser_utils import parse_input_to_solving, x_sym
    from real_roots import real_odd_roots

    from solving import limit, oo, sstr

    form = calculation._parse_answer(form_text)
    a, b = parse_input_to_solving(lower_text), parse_input_to_solving(upper_text)
    sign = 1
    if bool(a > b):
        a, b, sign = b, a, -1
    real = real_odd_roots(form, a, b)
    ends = []
    for end, side in ((b, "-"), (a, "+")):
        value = None
        if end.is_finite:
            with suppress(Exception):
                value = real.subs(x_sym, end)
        if not _finite_real(value):
            with suppress(Exception):
                value = limit(real, x_sym, end, side)
        if not _finite_real(value) and value not in (oo, -oo):
            return None
        ends.append(value)
    difference = ends[0] - ends[1]
    if any(end in (oo, -oo) for end in ends):
        return DIVERGES if difference in (oo, -oo) else None
    return sstr(tidy_result(sign * difference))


def _finite_real(value) -> bool:
    """Decided numerically: SymPy cannot always tell that a value such as Si(1) is real."""
    return (
        value is not None
        and not getattr(value, "free_symbols", True)
        and _real_number(value) is not None
    )


# Results in the shapes calculation.build_record reads.


def _from_form(path, context, form: str) -> dict:
    from formatting import format_result_for_display, pretty_math_str

    expr = calculation._parse_answer(str(form))
    if path == "improper":
        return {"type": "exact", "expr": expr, "numeric": None}
    if not context["lower"]:
        return {
            "kind": "indefinite",
            "shown_func": context["resolved_func"],
            "display_str": pretty_math_str(expr),
            "raw_result": str(form),
            "raw_type": "exact",
            "numeric_value": None,
            "closed_form": True,
        }
    return {
        "kind": "definite",
        "lower_text": context["lower"],
        "upper_text": context["upper"],
        "display_str": format_result_for_display(expr)["display"],
        "raw_result": str(form),
        "raw_type": "exact",
        "numeric_value": _real_number(expr),
        "numeric_err": None,
    }


def _divergent(path, context) -> dict:
    if path == "improper":
        return {"type": "divergent", "expr": None, "numeric": None}
    return {
        "kind": "definite",
        "lower_text": context["lower"],
        "upper_text": context["upper"],
        "display_str": calculation.DIVERGENT,
        "raw_result": "",
        "raw_type": "divergent",
        "numeric_value": None,
        "numeric_err": None,
    }


def _failure(engine, path, context, failure) -> dict:
    if path == "improper":
        result = {"type": "unevaluated", "expr": None, "numeric": None}
    elif context["lower"]:
        result = {
            "kind": "definite",
            "lower_text": context["lower"],
            "upper_text": context["upper"],
            "display_str": calculation.NO_CLOSED_FORM,
            "raw_result": "",
            "raw_type": "unevaluated",
            "numeric_value": None,
            "numeric_err": None,
        }
    else:
        result = {
            "kind": "indefinite",
            "shown_func": context["resolved_func"],
            "display_str": calculation.NO_CLOSED_FORM,
            "raw_result": "",
            "raw_type": "unevaluated",
            "numeric_value": None,
            "closed_form": False,
        }
    return {**result, "engine": engine, "engine_failure": failure}


def _real_number(expr) -> float | None:
    try:
        value = complex(expr.evalf(30))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return None
    return value.real


# The check Auto would have made.


def _check(path, context, result, cancel) -> str:
    if result.get("kind") == "indefinite":
        from answer_checks import CHECK_RANGE, antiderivative_matches
        from parser_utils import evaluate_symbolic_function
        from real_roots import real_odd_roots

        try:
            expr = evaluate_symbolic_function(context["resolved_func"])
            form = real_odd_roots(calculation._parse_answer(result["raw_result"]), *CHECK_RANGE)
        except Exception:
            return "failed"
        return "passed" if antiderivative_matches(expr, form) else "failed"
    if "divergent" in (result.get("type"), result.get("raw_type")):
        return "unchecked"
    import symbolic_methods

    exact = result["expr"] if path == "improper" else _parsed(result["raw_result"])
    value = None if exact is None else _real_number(exact)
    try:
        number, _error = symbolic_methods.numerical_fallback(
            context["resolved_func"], context["lower"], context["upper"], cancel=cancel
        )
    except CalculationCancelled:
        raise
    except Exception:
        number = None
    if number is None or not math.isfinite(number):
        # The quadrature refuses a singularity inside the interval. An
        # antiderivative that jumps there gives a finite but wrong value, so
        # integrate up to each singular point from both sides instead.
        across = _value_across_singularities(context)
        if across is None:
            return "unchecked"
        number, error = across
        if not math.isfinite(number) or error > 1e-6 * max(1.0, abs(number)):
            return "failed"  # The integral does not converge there.
    if value is None:
        return "failed"
    return "passed" if symbolic_methods._agree(value, float(number)) else "failed"


def _value_across_singularities(context):
    """Tanh-sinh quadrature split at the singular points inside (a, b): (value, error) or None."""
    try:
        from mpmath import mp, quad
        from parser_utils import evaluate_symbolic_function, parse_input_to_float, x_sym

        from solving import Interval, lambdify, singularities

        lower = parse_input_to_float(context["lower"])
        upper = parse_input_to_float(context["upper"])
        if not (math.isfinite(lower) and math.isfinite(upper)) or lower == upper:
            return None
        sign = 1 if lower < upper else -1
        lower, upper = sorted((lower, upper))
        expr = evaluate_symbolic_function(context["resolved_func"])
        points = singularities(expr, x_sym, Interval.open(lower, upper))
        if not points.is_FiniteSet or not points:
            return None
        cuts = sorted(float(point) for point in points)
        function = lambdify(x_sym, expr, "mpmath")
        with mp.workdps(20):
            value, error = quad(
                lambda t: mp.re(function(t)), [lower, *cuts, upper], error=True, maxdegree=8
            )
        return sign * float(value), float(error)
    except Exception:
        return None


def _parsed(text):
    try:
        return calculation._parse_answer(str(text))
    except Exception:
        return None


__all__ = [
    "DIVERGES",
    "ENGINE_NAMES",
    "SYMBOLIC_ENGINES",
    "antiderivative_difference",
    "engine_available",
    "engine_result",
]
