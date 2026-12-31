"""Where a formula has something narrow, and how narrow it is, read from the formula itself.

exp(-(10^6 x - 123457)^2) is 0 at every sample that a quadrature would take, 1/(1 + 10^18 x^2)
nearly so. Two rules that miss the same peak agree with each other, and so does a wrong
antiderivative that was tested beside it. So the centre and the width come from algebra:

- exp(g) is largest where g' = 0, and as wide as g takes to fall by 1;
- 1/(1 + exp(g)), tanh(g), atan(g), erf(g) change where g = 0, over a distance 1/|g'|;
- a power or logarithm of a polynomial changes beside each of its roots c + d*i, over a
  distance d. Waves in the polynomial, as in 1/(x^2 + 10^12 + sin(x)), are left out of it.
"""

from __future__ import annotations

import math
from functools import lru_cache

MOST = 24
MOST_DEGREE = 8


@lru_cache(maxsize=512)
def landmarks(expr) -> tuple[tuple[float, float], ...]:
    """(centre, width) of what is narrow in ``expr``, in x."""
    from parser_utils import x_sym

    from solving import (
        Function,
        Pow,
        asinh,
        atan,
        cosh,
        coth,
        csch,
        erf,
        erfc,
        exp,
        log,
        sech,
        sinh,
        tanh,
    )

    found: dict = {}

    def add(centre, width):
        if math.isfinite(centre) and math.isfinite(width) and width > 0:
            found.setdefault((round(centre, 14), float(f"{width:.3g}")), (centre, width))

    changes = (tanh, coth, sech, csch, cosh, sinh, atan, asinh, erf, erfc)
    for part in expr.atoms(Function, Pow):
        inside = part.args[0]
        if not part.has(x_sym):
            continue
        if isinstance(part, exp):
            _peaks(inside, x_sym, add)
            _changes(inside, x_sym, add)
        elif isinstance(part, Pow) and not part.base.has(x_sym):
            _peaks(part.exp * log(part.base), x_sym, add)
        elif isinstance(part, changes):
            _changes(inside, x_sym, add)
        elif isinstance(part, log) or (
            isinstance(part, Pow) and (part.exp.is_negative or not part.exp.is_Integer)
        ):
            _roots_beside(inside, x_sym, add)
    ordered = sorted(found.values(), key=lambda item: item[1])
    return tuple(ordered[:MOST])


def _roots(expr, x) -> list:
    """(root, how often) for the roots of a polynomial, or of a fraction's upper part."""
    import own_precision

    from solving import cos, sin, together

    expr = expr.replace(lambda part: isinstance(part, (sin, cos)) and part.has(x), lambda _w: 0)
    try:
        top = together(expr).as_numer_denom()[0].as_poly(x)
        if top is None or not 1 <= top.degree() <= MOST_DEGREE:
            return []
        parts = top.sqf_list()[1] if top.get_domain().is_Exact else [(top, 1)]
        mpmath = own_precision.context(50)
        found = []
        for part, times in parts:
            values = [mpmath.mpf(str(c.evalf(45))) for c in part.all_coeffs()]
            roots = mpmath.polyroots(values, maxsteps=200, extraprec=200)
            found += [(root, times) for root in roots]
        return found
    except Exception:
        return []


def _real_roots(expr, x) -> list:
    return [
        (root.real, times)
        for root, times in _roots(expr, x)
        if abs(root.imag) <= 1e-20 * (1 + abs(root))
    ]


def _peaks(exponent, x, add):
    from solving import lambdify

    slope = exponent.diff(x)
    if not slope.has(x):
        return
    for centre, times in _real_roots(slope, x):
        order = times + 1
        try:
            size = float(lambdify(x, exponent.diff(x, order), "mpmath")(centre))
        except Exception:
            continue
        if order % 2 == 0 and size < 0:
            add(float(centre), (-size / math.factorial(order)) ** (-1 / order))


def _changes(inside, x, add):
    slope = inside.diff(x)
    for centre, _times in _real_roots(inside, x):
        try:
            size = abs(float(slope.subs(x, _exact(centre))))
        except Exception:
            continue
        if size:
            add(float(centre), 1 / size)


def _exact(number):
    from solving import Float

    return Float(str(number), 40)


def _roots_beside(base, x, add):
    for root, _times in _roots(base, x):
        if abs(root.imag) > 1e-20 * (1 + abs(root)):
            add(float(root.real), abs(float(root.imag)))


# How far from the centre a quadrature divides: near the peak finely, then ever wider.
_NEAR = (0.0, 0.25, 1.0, 3.0, 6.0)


def divisions(expr, lower, upper) -> list[float]:
    """Points of (lower, upper) between which the formula is smooth on its own scale."""
    lo, hi = sorted((float(lower), float(upper)))
    if lo == hi:
        return []
    length = hi - lo
    points = set()
    for centre, width in landmarks(expr):
        if width >= length / 8 or not lo - 40 * width < centre < hi + 40 * width:
            continue
        near = min((abs(centre - end) for end in (lo, hi) if math.isfinite(end)), default=0.0)
        if not math.isfinite(length) and 0.05 <= width <= 20 and near <= 20:
            continue  # The rules for endless intervals look there anyway.
        steps = list(_NEAR)
        # The tail of 1/(1 + x^2) is long, so the steps grow until they leave the interval.
        reach = min(length, 1e12 * width) if math.isfinite(length) else 1e6 * width
        while steps[-1] * width < reach and len(steps) < 24:
            steps.append(steps[-1] * 5)
        for step in steps:
            points.update((centre - step * width, centre + step * width))
    inside = sorted(point for point in points if lo < point < hi)
    apart: list[float] = []
    for point in inside:
        if not apart or point - apart[-1] > 1e-13 * max(1.0, abs(point)):
            apart.append(point)
    return apart


def probes(*exprs) -> list:
    """Points at which a wrong formula shows: at each centre and on both sides of it. Only for
    what is narrow or far away, because ordinary points see the rest."""
    found: list[float] = []
    for expr in exprs:
        for centre, width in landmarks(expr):
            if width > 0.05 and abs(centre) < 8:
                continue
            found += [centre, centre - 0.7 * width, centre + 0.6 * width, centre + 1.7 * width]
    return found[:48]


__all__ = ["divisions", "landmarks", "probes"]
