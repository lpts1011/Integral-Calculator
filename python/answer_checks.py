"""Checks shared by the external engines before an answer is shown."""

import math

SAMPLE_POINTS = (-2.3, -0.7, 0.4, 1.3, 2.9)


def antiderivative_matches(expr, form):
    """Whether ``form`` differentiates to ``expr`` read on the app's real branch.

    Real roots appear as Abs(u)**(1/q)*sign(u), which differentiate badly
    symbolically, so the answer is differentiated numerically at 30 digits at
    points on both sides of 0. At least three points must be usable.
    """
    from mpmath import mp
    from parser_utils import x_sym
    from real_roots import real_odd_roots

    from solving import lambdify

    real = real_odd_roots(expr, min(SAMPLE_POINTS), max(SAMPLE_POINTS))
    function = lambdify(x_sym, real, "mpmath")
    primitive = lambdify(x_sym, form, "mpmath")
    checked = 0
    for point in SAMPLE_POINTS:
        try:
            with mp.workdps(30):
                wanted = complex(function(mp.mpf(point)))
                got = complex(mp.diff(primitive, mp.mpf(point)))
        except (TypeError, ValueError, ZeroDivisionError, ArithmeticError):
            continue
        if not all(math.isfinite(v.real) and math.isfinite(v.imag) for v in (wanted, got)):
            continue
        if abs(wanted.imag) > 1e-12 * (1 + abs(wanted.real)):
            continue
        if abs(got - wanted) > 1e-8 * (1 + abs(wanted)):
            return False
        checked += 1
    return checked >= 3
