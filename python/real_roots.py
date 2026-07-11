"""Real rational powers for definite integrals and real-valued input fields."""

from __future__ import annotations

from solving import Abs, I, Pow, sign
from solving.abc import x as x_sym
from solving.calculus.accumulationbounds import AccumBounds


def _odd_power(node):
    if not isinstance(node, Pow):
        return False
    exp = node.exp
    return exp.is_Rational and exp.q > 1 and exp.q % 2 == 1


def _base_sign(base, interval):
    """Return 1 or -1 for a one-sided range, and 0 when a sign change is possible."""
    if base.is_nonnegative:
        return 1
    if base.is_nonpositive:
        return -1
    if interval is None:
        return 0
    try:
        bounds = base.subs(x_sym, interval)
        if isinstance(bounds, AccumBounds):
            if bounds.min.is_extended_nonnegative:
                return 1
            if bounds.max.is_extended_nonpositive:
                return -1
    except (ArithmeticError, TypeError, ValueError, NotImplementedError):
        # Some functions have no interval arithmetic implementation.
        pass
    return 0


def real_odd_roots(expr, lower=None, upper=None):
    """Use the reduced denominator to choose the real branch of each odd root.

    Keep one-sided bases simple for symbolic integration. When the sign is
    uncertain, evaluate it at the actual argument, including between quadrature
    nodes and arbitrarily far out on an unbounded interval.
    """
    if not any(_odd_power(power) for power in expr.atoms(Pow)):
        return expr
    interval = None
    if lower is not None and upper is not None:
        lo, hi = sorted((lower, upper))
        interval = AccumBounds(lo, hi)

    def rewrite(power):
        base, exp = power.base, power.exp
        if base.has(I) or base.is_extended_real is False:
            return power
        direction = _base_sign(base, interval)
        if direction == 1:
            return power
        magnitude = (-base if direction == -1 else Abs(base)) ** abs(exp)
        if exp.p % 2:
            magnitude *= -1 if direction == -1 else sign(base)
        return 1 / magnitude if exp.p < 0 else magnitude

    # Replace from the inside out so an outer root sees its real-valued base.
    return expr.replace(_odd_power, rewrite)
