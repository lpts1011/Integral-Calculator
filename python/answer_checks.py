"""Checks shared by the external engines before an answer is shown."""

import math

SAMPLE_POINTS = (-2.3, -0.7, 0.4, 1.3, 2.9)
# Used when fewer than three of SAMPLE_POINTS are in the integrand's real
# domain, as for asin(x) on [-1, 1] or log(x - 1) for x > 1.
EXTRA_POINTS = (
    -9.7,
    -6.1,
    -3.7,
    -1.9,
    -0.93,
    -0.55,
    -0.21,
    0.13,
    0.31,
    0.62,
    0.87,
    1.7,
    2.3,
    3.4,
    4.6,
    7.3,
    9.1,
)
CHECK_RANGE = (min(EXTRA_POINTS), max(EXTRA_POINTS))


def antiderivative_matches(expr, form):
    return derivative_check(expr, form) == "passed"


def derivative_check(expr, form):
    """Whether ``form`` differentiates to ``expr`` read on the app's real branch.

    Real roots appear as Abs(u)**(1/q)*sign(u), which differentiate badly
    symbolically, so the answer is differentiated numerically at 30 digits at
    points on both sides of 0. At least three points must be usable; any point
    that cannot be evaluated (including functions mpmath lacks) is skipped, and
    any other failure means "not verified". Where the formula has something narrow, as
    exp(-(x - 30)^2) has at 30, it is checked there as well: log(exp(x)) differentiates to
    1 + exp(-(x - 30)^2) at every other point.
    """
    from landmarks import probes
    from mpmath import mp
    from parser_utils import x_sym
    from real_roots import real_odd_roots

    from solving import exp_polar, lambdify, unpolarify

    try:
        real = real_odd_roots(expr, *CHECK_RANGE)
        function = lambdify(x_sym, real, "mpmath")
        # SymPy answers can hold exp_polar, which mpmath does not define.
        plain = unpolarify(form)
        if plain.has(exp_polar):
            # Hypergeometric arguments can retain a polar factor. Preserve its
            # branch and evaluate the derivative before substituting the point.
            derivative = form.diff(x_sym)
            primitive = None
        else:
            primitive = lambdify(x_sym, plain, "mpmath")
    except Exception:
        return "unchecked"
    checked = 0
    narrow = probes(expr)
    for points in (SAMPLE_POINTS, EXTRA_POINTS):
        for point in (*narrow, *points):
            try:
                with mp.workdps(30):
                    wanted = complex(function(mp.mpf(point)))
                    if primitive is None:
                        got = complex(derivative.evalf(30, subs={x_sym: point}, maxn=50))
                    else:
                        got = complex(mp.diff(primitive, mp.mpf(point)))
            except Exception:
                continue
            if not all(math.isfinite(v.real) and math.isfinite(v.imag) for v in (wanted, got)):
                continue
            if abs(wanted.imag) > 1e-12 * (1 + abs(wanted.real)):
                continue
            if abs(got - wanted) > 1e-8 * (1 + abs(wanted)):
                return "failed"
            checked += 1
        narrow = []
        if checked >= 3:
            return "passed"
    return "unchecked"
