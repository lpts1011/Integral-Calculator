"""One check for every candidate answer, whichever engine or path produced it.

Auto, Complex Mode, the engine comparison and the FriCAS verification row all
judge a candidate here: an antiderivative by differentiating it back
(answer_checks), a definite value against an independent numerical value.
"""

from __future__ import annotations

import math

from integration_engine import CalculationCancelled


def _parse_answer(text):
    from calculation import _parse_answer as parse

    return parse(text)


def agrees_with_number(path: str, result: dict, form: str, context=None) -> bool:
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
        expr = parse_expr(form)
        value = complex(expr.evalf(30))
    except (TypeError, ValueError):
        return False
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return False
    if not _agree(value.real, float(number)):
        return False
    return context is None or _has_small_part(context, expr)


def real_number(expr) -> float | None:
    try:
        value = complex(expr.evalf(30))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return None
    return value.real


def verify(path, context, result, cancel=None) -> str:
    """passed, failed or unchecked: a candidate from any engine, checked one way.

    An antiderivative must differentiate back to the integrand on the real
    branch. A definite value must agree with an independent quadrature; when the
    quadrature refuses a singular point inside the interval, the integral is
    taken up to it from both sides instead, and a divergent one fails.
    """
    if result.get("kind") == "indefinite":
        from answer_checks import CHECK_RANGE, derivative_check
        from parser_utils import evaluate_symbolic_function
        from real_roots import real_odd_roots

        try:
            expr = evaluate_symbolic_function(context["resolved_func"])
            form = real_odd_roots(_parse_answer(result["raw_result"]), *CHECK_RANGE)
        except Exception:
            return "unchecked"
        from solving import ceiling, floor

        if expr.has(floor, ceiling):
            # x*floor(x) differentiates back to floor(x) but jumps at each integer.
            return "failed"
        return derivative_check(expr, form)
    if "divergent" in (result.get("type"), result.get("raw_type")):
        return "unchecked"
    import symbolic_methods

    exact = result["expr"] if path == "improper" else parsed(result["raw_result"])
    value = None if exact is None else real_number(exact)
    reference = context.get("_reference")
    number = reference() if reference else reference_number(context, cancel)
    if number is None:
        return "unchecked"
    if not math.isfinite(number):
        return "failed"
    if value is None:
        return "failed"
    if not symbolic_methods._agree(value, float(number)):
        return "failed"
    return "passed" if _has_small_part(context, exact) else "failed"


def _has_small_part(context, form) -> bool:
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving
    from symbolic_methods import corrected_small_part

    ends = (parse_input_to_solving(context[key]) for key in ("lower", "upper"))
    expr = evaluate_symbolic_function(context["resolved_func"])
    return corrected_small_part(expr, *ends, form) is None


def settle(path, context, result, analysis, cancel=None):
    """The answer to show beside a point that the analysis could not judge.

    F(b) - F(a) is finite even when F jumps or runs away inside the interval, and an odd
    integrand looks like 0. A number that contradicts the exact value takes its place. Where
    there is none, an antiderivative may show that the integral diverges. If it does not, the
    value stays and says that nothing could confirm it."""
    points = (analysis or {}).get("points") or []
    unclear = [point for point in points if point["kind"] == "unclear"]
    kind = result.get("raw_type", result.get("type"))
    if not unclear or not context.get("lower") or kind not in ("exact", "recognized"):
        return result
    if any(_looks_like_a_pole(context, point["x"]) for point in unclear):
        # Both the formula and the quadrature give 0 for x/(x^6 - 3x^2 - 1) from -2 to 2,
        # because its poles lie on either side of 0. Neither proves anything there.
        from symbolic_methods import NOT_CONVERGED_MESSAGE

        raise ValueError(NOT_CONVERGED_MESSAGE)
    verdict = verify(path, context, result, cancel)
    if verdict == "passed":
        return result
    import calculation

    if runs_away(context, unclear, cancel):
        return calculation.divergent_result(path, context)
    if verdict == "unchecked":
        return {**result, "unchecked": True}
    engine = {key: result[key] for key in ("engine",) if key in result}
    return {**calculation.numerical_fallback_result(context, path, cancel=cancel), **engine}


def _looks_like_a_pole(context, place) -> bool:
    """Whether h |f| does not fall towards the point, as it does for all that is integrable."""
    import own_precision
    from parser_utils import evaluate_symbolic_function, x_sym

    mpmath = own_precision.context(30)
    function = own_precision.function(
        x_sym, evaluate_symbolic_function(context["resolved_func"]), 30
    )
    for side in (-1, 1):
        try:
            # Several places for each distance, because floor(1/x) hides at 1/1000.
            far, middle, near = (
                max(
                    share * h * abs(function(mpmath.mpf(place) + side * share * h))
                    for share in (mpmath.mpf("0.531"), mpmath.mpf("0.877"), mpmath.mpf("1.273"))
                )
                for h in (mpmath.mpf(10) ** -k for k in (3, 6, 9))
            )
            if near and near >= far / 2 and middle >= far / 2:
                return True
        except Exception:
            continue
    return False


RUNS_AWAY_SECONDS = 3.0


def runs_away(context, points, cancel=None) -> bool:
    """Whether an antiderivative has no finite limit at one of the points."""
    from symbolic_service import run_isolated

    args = (
        context["resolved_func"],
        context["lower"],
        context["upper"],
        [point["text"] for point in points],
    )
    try:
        return run_isolated(_no_finite_limit, args, timeout=RUNS_AWAY_SECONDS, cancel=cancel)
    except CalculationCancelled:
        raise
    except Exception:
        return False


def _no_finite_limit(func, lower, upper, points) -> bool:
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
    from symbolic_methods import _diverges, safe_integrate

    from solving import Integral, Limit, limit

    form = safe_integrate(evaluate_symbolic_function(func), x_sym)
    if form.has(Integral):
        return False
    lo, hi = sorted((parse_input_to_solving(end) for end in (lower, upper)), key=float)
    for text in points:
        point = parse_input_to_solving(text)
        for side, inside in (("+", point < hi), ("-", point > lo)):
            if inside:
                end = limit(form, x_sym, point, side)
                if not end.has(Limit) and _diverges(end):
                    return True
    return False


def reference_number(context, cancel):
    import symbolic_methods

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
        across = value_across_singularities(context)
        if across is None:
            return None
        number, error = across
        if not math.isfinite(number) or error > 1e-6 * max(1.0, abs(number)):
            return math.nan  # The integral does not converge there.
    return float(number)


def value_across_singularities(context):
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


def parsed(text):
    try:
        return _parse_answer(str(text))
    except Exception:
        return None


__all__ = [
    "agrees_with_number",
    "parsed",
    "real_number",
    "settle",
    "value_across_singularities",
    "verify",
]
