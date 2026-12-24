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
