import math
from itertools import pairwise

from formatting import is_complicated, pretty_math_str
from numeric_methods import build_numeric_callable
from parser_utils import (
    PARSER_TRANSFORMATIONS,
    SAFE_GLOBALS,
    SAFE_LOCALS,
    evaluate_symbolic_function,
    normalize_input_text,
    parse_input_to_solving,
    reject_unknown_functions,
    x_sym,
)
from symbolic_methods import compute_general_integral, contradicting_numeric_value
from tab2_logic import compute_segmented_numerical_integral

from solving.core.function import Derivative, diff
from solving.core.numbers import E, Float, Integer, Rational, pi
from solving.core.relational import Eq
from solving.core.symbol import Symbol, symbols
from solving.functions import Abs, Max, Min, Piecewise, cos, cot, csc, sec, sin, sqrt, tan
from solving.integrals.integrals import Integral, integrate
from solving.parsing.solving_parser import parse_expr
from solving.printing.latex import latex
from solving.simplify.simplify import simplify
from solving.solvers.solvers import solve

theta_sym = symbols("theta")
u_sym = symbols("u")


def _parse_with_symbols(expr_text, symbols_by_name):
    local_dict = dict(SAFE_LOCALS)
    local_dict.update(symbols_by_name)
    expr = parse_expr(
        normalize_input_text(expr_text).strip(),
        local_dict=local_dict,
        global_dict=SAFE_GLOBALS,
        transformations=PARSER_TRANSFORMATIONS,
        evaluate=True,
    )
    reject_unknown_functions(expr)
    allowed_symbols = set(symbols_by_name.values())
    unknown = expr.free_symbols - allowed_symbols
    if unknown:
        names = ", ".join(sorted(str(symbol) for symbol in unknown))
        raise ValueError(f"Unknown variables: {names}")
    return expr


def _exact_latex(expr):
    """LaTeX for an exact result, or None when only its number is readable."""
    if expr is None or expr.has(Integral) or is_complicated(expr):
        return None
    return latex(expr)


def _closed_form(exact):
    """The simplified exact value, or None when integrate left an Integral."""
    if isinstance(exact, Integral) or exact.has(Integral):
        return None
    return simplify(exact)


def _geometric_bounds(lower_text, upper_text):
    """Geometric measures do not change sign when limits are reversed."""
    bounds = (parse_input_to_solving(lower_text), parse_input_to_solving(upper_text))
    return tuple(sorted(bounds, key=lambda value: float(value.evalf())))


def compute_polar_area(radius_expr, lower_text, upper_text):
    radius = _parse_with_symbols(radius_expr, {"theta": theta_sym, "t": theta_sym})
    lower, upper = _geometric_bounds(lower_text, upper_text)
    area_expr = Rational(1, 2) * radius**2
    exact = integrate(area_expr, (theta_sym, lower, upper))
    closed, numeric, _ = _definite_value(area_expr, theta_sym, lower, upper, exact)
    return {
        "integrand": pretty_math_str(area_expr),
        "exact": None if closed is None else pretty_math_str(closed),
        "numeric": numeric,
        "latex": {"integrand": latex(area_expr), "exact": _exact_latex(closed)},
    }


def substitution_integral_helper(func_str, substitution_text):
    expr = evaluate_symbolic_function(func_str)
    if "=" in substitution_text:
        _, rhs = substitution_text.split("=", 1)
    else:
        rhs = substitution_text
    u_expr = evaluate_symbolic_function(rhs)
    du_dx = diff(u_expr, x_sym)
    solutions = solve(Eq(u_sym, u_expr), x_sym)
    if not solutions:
        raise ValueError("Could not solve the substitution for x.")
    # u = x^2 gives x = ±sqrt(u); textbooks use the positive branch.
    x_of_u = next((s for s in solutions if not s.could_extract_minus_sign()), solutions[0])
    transformed = simplify(expr.subs(x_sym, x_of_u) * diff(x_of_u, u_sym))
    return {
        "u": pretty_math_str(u_expr),
        "du_dx": pretty_math_str(du_dx),
        "x_of_u": pretty_math_str(x_of_u),
        "transformed_integrand": pretty_math_str(transformed),
        "latex": {
            "u": latex(u_expr),
            "du_dx": latex(du_dx),
            "x_of_u": latex(x_of_u),
            "transformed_integrand": latex(transformed),
        },
    }


def integration_by_parts_helper(u_text, dv_text):
    u_expr = evaluate_symbolic_function(u_text)
    dv_expr = evaluate_symbolic_function(dv_text)
    du_expr = diff(u_expr, x_sym)
    v_expr = integrate(dv_expr, x_sym)
    remaining = simplify(v_expr * du_expr)
    formula_rhs = simplify(u_expr * v_expr - integrate(remaining, x_sym))
    return {
        "u": pretty_math_str(u_expr),
        "du": pretty_math_str(du_expr),
        "dv": pretty_math_str(dv_expr),
        "v": pretty_math_str(v_expr),
        "remaining_integrand": pretty_math_str(remaining),
        "result": pretty_math_str(formula_rhs),
        "latex": {
            "u": latex(u_expr),
            "du": latex(du_expr),
            "dv": latex(dv_expr),
            "v": latex(v_expr),
            "remaining_integrand": latex(remaining),
            "result": latex(formula_rhs),
        },
    }


def compute_area_breakdown(func_str, lower_text, upper_text):
    expr = evaluate_symbolic_function(func_str)
    lower = float(parse_input_to_solving(lower_text).evalf())
    upper = float(parse_input_to_solving(upper_text).evalf())
    lo, hi = sorted((lower, upper))
    signed_forward, signed_error, _ = compute_segmented_numerical_integral(
        expr,
        "Auto",
        build_numeric_callable(expr),
        lo,
        hi,
    )
    # Keep the original structure: rewriting Abs(exp(...)) with complex-symbol
    # assumptions hides the quadratic peak from structural breakpoint detection.
    absolute_expr = Abs(expr, evaluate=False)
    absolute, absolute_error, _ = compute_segmented_numerical_integral(
        absolute_expr,
        "Auto",
        build_numeric_callable(absolute_expr),
        lo,
        hi,
    )
    # Round-off leaves about 1e-16 of the area where the parts cancel exactly:
    # sin(x) on [0, 2π] gave 2.22e-16. A value inside its own error estimate,
    # or a trillionth of the absolute area, is shown as 0.
    if abs(signed_forward) <= max(1e-12 * absolute, abs(signed_error or 0.0)):
        signed_forward = 0.0
    positive = max(0.0, (absolute + signed_forward) / 2)
    negative_signed = min(0.0, (signed_forward - absolute) / 2)
    # Adding 0.0 turns -0.0 into 0.0, so reversed limits never show "-0".
    signed = (signed_forward if lower <= upper else -signed_forward) + 0.0
    return {
        "signed": signed,
        "absolute": absolute,
        "positive_area": positive,
        "negative_area": abs(negative_signed),
        "negative_signed": negative_signed,
        "signed_error": signed_error,
        "absolute_error": absolute_error,
    }


def compute_arc_length(func_str, lower_text, upper_text):
    expr = evaluate_symbolic_function(func_str)
    lower, upper = _geometric_bounds(lower_text, upper_text)
    slope = diff(expr, x_sym)
    if slope.has(Derivative):
        # |f| and sign(f) have no derivative for a complex x; on the real line they do.
        real_x = Symbol("x", real=True)
        slope = diff(expr.subs(x_sym, real_x), real_x).subs(real_x, x_sym)
    integrand = sqrt(1 + slope**2)
    try:
        exact = integrate(integrand, (x_sym, lower, upper))
    except Exception:  # SymPy raises many types when it cannot split |f|.
        exact = None
    closed, numeric, error = _definite_value(integrand, x_sym, lower, upper, exact)
    return {
        "integrand": pretty_math_str(integrand),
        "exact": None if closed is None else pretty_math_str(closed),
        "numeric": numeric,
        "error": error,
        "latex": {"integrand": latex(integrand), "exact": _exact_latex(closed)},
    }


SHELL_OVERLAP_NOTE = (
    "The region lies on both sides of the y-axis. Shells use the radius r = |x|, "
    "and where the two sides overlap, the overlap is counted once."
)


def _shell_integrand(expr, lower, upper):
    """Shell integrand for turning the region between y = f(x) and the x-axis
    about the y-axis.

    Returns ``(integrand, variable, lower, upper, overlaps)``. A shell at radius
    r is as tall as the region is at x = r and x = -r together. On one side of
    the axis that is |f(x)|. When the limits cross the axis, both sides sweep
    the same shells, so the union of their heights is counted once instead of
    adding (or cancelling) the two sides.
    """
    if lower >= 0 or upper <= 0:
        side = {"nonnegative": True} if lower >= 0 else {"nonpositive": True}
        x = Symbol("x", **side)
        return 2 * pi * Abs(x) * Abs(expr.subs(x_sym, x)), x, lower, upper, False
    r = Symbol("r", nonnegative=True)
    right, left = expr.subs(x_sym, r), expr.subs(x_sym, -r)
    near, far = sorted((-lower, upper), key=lambda value: float(value.evalf()))
    both = Max(0, right, left) - Min(0, right, left)
    if near == far:
        height = both
    else:
        outer = Abs(right if upper == far else left)
        height = Piecewise((both, r <= near), (outer, True))
    return 2 * pi * r * height, r, Integer(0), far, True


def _definite_number(exact):
    """The closed form of a definite integral, or None if integrate gave up."""
    if exact is None:
        return None
    closed = _closed_form(exact)
    if closed is None or closed.has(Piecewise) or not closed.is_number:
        return None
    return closed


def _definite_value(integrand, variable, lower, upper, exact):
    """Closed form (or None), number and error estimate of a definite integral.

    ``exact`` is what integrate returned. Its closed form is dropped when the
    checked numerical engine contradicts it (see contradicting_numeric_value).
    """
    closed = _definite_number(exact)
    finite = bool(lower.is_finite and upper.is_finite)
    as_x = integrand.subs(variable, x_sym)
    if closed is not None:
        numeric = float(closed.evalf())
        checked = (
            contradicting_numeric_value(as_x, float(lower), float(upper), numeric)
            if finite
            else None
        )
        if checked is None:
            return closed, numeric, None
        return None, checked[0], checked[1]
    if finite:
        numeric, error, _ = compute_segmented_numerical_integral(
            as_x,
            "Auto",
            build_numeric_callable(as_x),
            float(lower),
            float(upper),
        )
        return None, numeric, error
    return None, float(Integral(integrand, (variable, lower, upper)).evalf()), None


def compute_revolution_volume(func_str, lower_text, upper_text, axis="x"):
    expr = evaluate_symbolic_function(func_str)
    lower, upper = _geometric_bounds(lower_text, upper_text)
    axis = axis.strip().lower()
    note = None
    if axis == "x":
        integrand, variable, lo, hi = pi * expr**2, x_sym, lower, upper
        exact = integrate(integrand, (x_sym, lower, upper))
    elif axis == "y":
        integrand, variable, lo, hi, overlaps = _shell_integrand(expr, lower, upper)
        note = SHELL_OVERLAP_NOTE if overlaps else None
        try:
            exact = integrate(integrand.rewrite(Piecewise), (variable, lo, hi))
        except Exception:  # SymPy raises many types when it cannot split |f|.
            exact = None
    else:
        raise ValueError("Axis must be x or y.")
    closed, numeric, _ = _definite_value(integrand, variable, lo, hi, exact)
    return {
        "integrand": pretty_math_str(integrand),
        "exact": None if closed is None else pretty_math_str(closed),
        "numeric": numeric,
        "note": note,
        "latex": {"integrand": latex(integrand), "exact": _exact_latex(closed)},
    }


def verify_antiderivative(func_str, antiderivative_str):
    expr = evaluate_symbolic_function(func_str)
    antiderivative = evaluate_symbolic_function(antiderivative_str)
    difference = simplify(diff(antiderivative, x_sym) - expr)
    return {
        "ok": difference == 0,
        "difference": pretty_math_str(difference),
    }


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


def compute_geometry_bundle(function, lower, upper, axis):
    return compute_arc_length(function, lower, upper), compute_revolution_volume(
        function, lower, upper, axis
    )


# Sign changes of f - g are looked for between this many samples; each is then
# located with Brent's method.
CROSSING_SAMPLES = 4001


_PERIODIC = (sin, cos, tan, sec, csc, cot)


def _solved_meeting_points(difference):
    """Real x where f - g is 0, solved exactly, and whether the list is complete.

    For a rational f - g every root is found. For other non-periodic functions
    (√x, e^x, log x) solve usually finds them all, but this is not certain, so
    the interval is still searched numerically for crossings. Periodic
    functions are not solved: solve returns one period of their solutions.
    """
    if difference.has(*_PERIODIC):
        return None, False
    complete = difference.is_rational_function(x_sym)
    numerator = difference.as_numer_denom()[0] if complete else difference
    if numerator.is_zero:
        return [], True
    try:
        roots = solve(numerator, x_sym)
    except Exception:  # solve raises NotImplementedError and others it cannot handle.
        return None, False
    points = []
    for root in roots:
        try:
            value = float(root.evalf())
        except (TypeError, ValueError):
            continue  # Not real.
        # √x - x² also has the root of the squared equation; check it is a zero.
        if math.isfinite(value) and abs(complex(difference.subs(x_sym, root).evalf())) <= 1e-9:
            points.append(root)
    return sorted(set(points), key=lambda value: float(value.evalf())), complete


def _numeric_crossings(difference, function, lo, hi):
    """Points inside (lo, hi) where f - g changes sign, found numerically."""
    from integration_engine import structural_points
    from numeric_methods import numeric_values
    from scipy.optimize import brentq

    import calengine as np

    xs = np.unique(
        np.concatenate(
            (
                np.linspace(lo, hi, CROSSING_SAMPLES),
                np.asarray(structural_points(difference, lo, hi), dtype=float),
            )
        )
    )
    with np.errstate(all="ignore"):
        ys = numeric_values(function, xs)
    crossings = []
    for index in range(len(xs) - 1):
        y0, y1 = ys[index], ys[index + 1]
        if not (np.isfinite(y0) and np.isfinite(y1)):
            continue
        if y0 == 0 and index > 0:
            point = float(xs[index])
        elif y0 * y1 < 0:
            point = brentq(
                lambda value: float(function(value)), xs[index], xs[index + 1], xtol=1e-14
            )
            # A pole also changes sign; a crossing must be a real zero.
            if not abs(float(function(point))) <= 1e-8 * max(1.0, min(abs(y0), abs(y1))):
                continue
        else:
            continue
        if not crossings or point - crossings[-1] > 1e-9:
            crossings.append(point)
    return crossings


def _exact_point(difference, point, candidates=()):
    """An exact form of a numerical meeting point (π/4, √2, ...), or the float."""
    from solving.simplify.simplify import nsimplify

    for candidate in candidates:
        if abs(float(candidate.evalf()) - point) <= 1e-9 * max(1.0, abs(point)):
            return candidate
    try:
        guess = nsimplify(point, [pi, E], tolerance=1e-10)
        if difference.subs(x_sym, guess).equals(0):
            return guess
    except Exception:  # A guess that cannot be checked is not used.
        pass
    return Float(point)


def compute_area_between(f_text, g_text, lower_text="", upper_text=""):
    """Area between y = f(x) and y = g(x).

    With both limits empty, the region runs between the outermost points where
    the curves meet (polynomial and rational functions only). The interval is
    split wherever f - g changes sign, and each piece integrates the upper
    curve minus the lower one. The exact total is kept only when the checked
    numerical engine agrees with it.
    """
    f_expr = evaluate_symbolic_function(f_text)
    g_expr = evaluate_symbolic_function(g_text)
    difference = simplify(f_expr - g_expr)
    function = build_numeric_callable(difference)
    if bool(lower_text.strip()) != bool(upper_text.strip()):
        raise ValueError(
            "Enter both limits, or leave both empty to use the points where the curves meet."
        )

    exact_points, complete = _solved_meeting_points(difference)
    from_meetings = not lower_text.strip()
    if from_meetings:
        if exact_points is None:
            raise ValueError(
                "Enter the limits: meeting points of periodic functions such as sin x "
                "are not found automatically."
            )
        if len(exact_points) < 2:
            raise ValueError(
                "The curves meet in fewer than two points, so they enclose no region; enter the limits."
            )
        lower, upper = exact_points[0], exact_points[-1]
    else:
        lower, upper = _geometric_bounds(lower_text, upper_text)
    lo, hi = float(lower.evalf()), float(upper.evalf())
    if not (math.isfinite(lo) and math.isfinite(hi)):
        raise ValueError("Area between curves needs finite limits.")

    if complete:
        inside = [point for point in exact_points if lo < float(point.evalf()) < hi]
    else:
        inside = [
            _exact_point(difference, point, exact_points or ())
            for point in _numeric_crossings(difference, function, lo, hi)
        ]
    meetings = [point for point in (exact_points or ()) if float(point.evalf()) in (lo, hi)]
    meetings = sorted({*meetings, *inside}, key=lambda value: float(value.evalf()))
    edges = [lower, *inside, upper]

    pieces, exact_total, numeric_total, error_total = [], Integer(0), 0.0, 0.0
    for left, right in pairwise(edges):
        a, b = float(left.evalf()), float(right.evalf())
        if a == b:
            continue
        # Off the midpoint, where a pole such as 1/x at 0 can sit.
        sample = float(function(a + (b - a) * 0.4142135623730951))
        if not math.isfinite(sample):
            raise ValueError("Function is not finite on the interval.")
        sign = 1 if sample >= 0 else -1
        height = difference if sign > 0 else -difference
        top, bottom = (f_expr, g_expr) if sign > 0 else (g_expr, f_expr)
        value, error, _ = compute_segmented_numerical_integral(
            sign * difference,
            "Auto",
            build_numeric_callable(sign * difference),
            a,
            b,
        )
        numeric_total += value
        error_total += abs(error or 0.0)
        pieces.append((left, right, top, bottom))
        if exact_total is not None:
            try:
                part = integrate(height, (x_sym, left, right))
            except Exception:  # SymPy raises many types for hard integrands.
                part = None
            if (
                part is None
                or part.has(Integral)
                or not part.is_number
                or left.has(Float)
                or right.has(Float)
            ):
                exact_total = None
            else:
                exact_total += part

    closed = None
    if exact_total is not None:
        closed = simplify(exact_total)
        if not (
            closed.is_number
            and abs(float(closed.evalf()) - numeric_total)
            <= 1e-6 * max(1.0, abs(numeric_total)) + error_total
        ):
            closed = None  # The symbolic engine disagrees with the checked number.

    def shown(point):
        # A meeting point found only numerically is shown to 10 digits.
        return Float(point, 10) if isinstance(point, Float) else point

    def height(top, bottom, render, opening="(", closing=")"):
        """Upper minus lower curve, bracketing the lower one only when needed:
        x + 2 - x^2, but sin(x) - (x/2 - 1)."""
        if bottom == 0:
            return render(top)
        if bottom.is_Add or bottom.could_extract_minus_sign():
            return f"{render(top)} - {opening}{render(bottom)}{closing}"
        return f"{render(top)} - {render(bottom)}"

    piece_rows = []
    for left, right, top, bottom in pieces:
        left, right = shown(left), shown(right)
        inner = height(top, bottom, latex, r"\left(", r"\right)")
        piece_rows.append(
            {
                "latex": rf"\int_{{{latex(left)}}}^{{{latex(right)}}}\left({inner}\right)dx",
                "text": f"∫[{pretty_math_str(left)}, {pretty_math_str(right)}] ({height(top, bottom, pretty_math_str)}) dx",
            }
        )

    return {
        "meetings": [pretty_math_str(shown(point)) for point in meetings],
        "limits_from_meetings": from_meetings,
        "lower": pretty_math_str(shown(lower)),
        "upper": pretty_math_str(upper),
        "pieces": piece_rows,
        "exact": None if closed is None else pretty_math_str(closed),
        "numeric": numeric_total + 0.0,
        "error": error_total,
        "latex": {
            "meetings": r",\ ".join(latex(shown(point)) for point in meetings),
            "exact": _exact_latex(closed),
        },
    }
