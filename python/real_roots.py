"""Odd roots of negative numbers as real roots: the cube root of -8 is -2.

The symbolic engine reads ``b**(1/3)`` as the principal (complex) root, and the
numerical engine gets NaN for a negative base. On a definite integral, every
odd root whose base is negative somewhere on the interval is rewritten in its
real form before either engine sees it. Roots whose base stays non-negative
are left as they are, so results that were already real do not change.
"""

from __future__ import annotations

import calengine as np
from solving import Abs, Pow, Rational, lambdify, sign
from solving.abc import x as x_sym

# Points that stand for an infinite end of the interval.
_FAR = np.logspace(-6, 6, 121)


def _sample_points(lower: float, upper: float):
    lo, hi = min(lower, upper), max(lower, upper)
    if np.isfinite(lo) and np.isfinite(hi):
        return np.unique(np.concatenate([np.linspace(lo, hi, 401), [lo, hi]]))
    if np.isfinite(lo):
        return np.concatenate([[lo], lo + _FAR])
    if np.isfinite(hi):
        return np.concatenate([[hi], hi - _FAR])
    return np.concatenate([-_FAR[::-1], [0.0], _FAR])


def _base_values(base, points):
    """The base's real values at the points, or None if any is not real."""
    try:
        values = np.asarray(lambdify(x_sym, base, "numpy")(points), dtype=complex)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    values = np.broadcast_to(values, points.shape)
    finite = values[np.isfinite(values)]
    if finite.size == 0 or np.any(np.abs(finite.imag) > 1e-12 * (1 + np.abs(finite.real))):
        return None
    return finite.real


def _real_power(base, exp: Rational, values):
    p, q = exp.p, exp.q
    magnitude = Rational(abs(p), q)
    if np.all(values <= 0):
        # The base is never positive: (-1)**p * (-b)**(p/q), which the engine integrates exactly.
        root = Pow(-base, magnitude)
        root = root if p % 2 == 0 else -root
    else:
        root = Pow(Abs(base), magnitude)
        if p % 2:
            root = sign(base) * root
    return 1 / root if p < 0 else root


def real_odd_roots(expr, lower: float, upper: float):
    """``expr`` with every odd root of a base that is negative on [lower, upper] made real."""
    points = _sample_points(lower, upper)

    def visit(node):
        if not node.args:
            return node
        node = node.func(*[visit(arg) for arg in node.args])
        if not isinstance(node, Pow):
            return node
        exp = node.exp
        if not exp.is_Rational or exp.is_Integer or exp.q % 2 == 0:
            return node
        values = _base_values(node.base, points)
        if values is None or not np.any(values < 0):
            return node
        return _real_power(node.base, exp, values)

    with np.errstate(all="ignore"):
        return visit(expr)
