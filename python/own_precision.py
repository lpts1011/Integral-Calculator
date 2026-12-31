"""mpmath with a precision of its own.

The precision of ``mpmath.mp`` belongs to the whole program. While one thread works at 100
digits another may set 15, and a quadrature that waits for its error to shrink then never
ends. Here every thread has contexts of its own, one for each number of digits.
"""

from __future__ import annotations

import threading

_own = threading.local()


def context(digits: int):
    """An mpmath context with this many digits, for this thread only."""
    from mpmath.ctx_mp import MPContext

    contexts = _own.__dict__.setdefault("contexts", {})
    if digits not in contexts:
        contexts[digits] = MPContext()
        contexts[digits].dps = digits
    return contexts[digits]


def function(variable, expr, digits: int, special=None):
    """``expr`` as a function of numbers of that context. ``special`` replaces functions."""
    from solving import lambdify

    own = context(digits)
    names = {
        name: getattr(own, name)
        for name in dir(own)
        if not name.startswith("_") and callable(getattr(own, name, None))
    }
    names |= {name: getattr(own, name) for name in ("pi", "e", "euler", "catalan", "inf", "nan")}
    return lambdify(variable, expr, [{**names, **(special or {})}, "mpmath"])


def quad(mpmath, integrand, places, *, error=False, **options):
    """mpmath.quad for values of any size. It stops at an absolute error, so that an integral
    of 1e-22 at 25 digits had three right ones. Here the function is brought to size 1."""
    size = mpmath.mpf(0)
    for left, right in zip(places, places[1:], strict=False):
        for share in ("0.03", "0.3", "0.5", "0.8", "0.98"):
            try:
                size = max(size, abs(integrand(_between(mpmath, left, right, share))))
            except (ZeroDivisionError, OverflowError, ValueError):
                continue
    if not size or not mpmath.isfinite(size) or 0.01 < size < 100:
        size = mpmath.mpf(1)
    found = mpmath.quad(lambda x: integrand(x) / size, places, error=error, **options)
    return (found[0] * size, found[1] * size) if error else found * size


def _between(mpmath, left, right, share):
    share = mpmath.mpf(share)
    if mpmath.isinf(left) and mpmath.isinf(right):
        return mpmath.tan((share - 0.5) * 3)
    if mpmath.isinf(right) or mpmath.isinf(left):
        end, way = (left, right) if mpmath.isinf(right) else (right, left)
        step = share / (1 - share)
        return end + step if way > 0 else end - step
    return left + (right - left) * share
