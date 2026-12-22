"""Conservative numerical identification for Auto results without a closed form."""

import math
import time

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

BUDGET_SECONDS = 2.0
CONSTANTS = ["pi", "sqrt(2)", "sqrt(3)", "sqrt(5)", "ln(2)", "ln(3)", "e"]


def _product(value):
    """pi^3/8 or pi^4/15: a product of powers of pi and small primes, or None.

    Found in milliseconds, where the general search reaches products last.
    """
    from mpmath import mp

    names = ("pi", "2", "3", "5", "7")
    logs = [mp.log(abs(value)), *(mp.log(mp.pi if name == "pi" else int(name)) for name in names)]
    found = mp.pslq(logs, tol=mp.mpf("1e-28"), maxcoeff=60, maxsteps=10000)
    if not found or not found[0]:
        return None
    powers = [
        f"{name}**({-power}/{found[0]})"
        for name, power in zip(names, found[1:], strict=True)
        if power
    ]
    return ("-" if value < 0 else "") + ("*".join(powers) or "1")


def _identify(text, lower, upper, reference, *, products_only=False):
    from mpmath import mp

    from solving import Float, lambdify, simplify, sstr

    expr = evaluate_symbolic_function(text)
    bounds = [parse_input_to_solving(s) for s in (lower, upper)]
    if any(item.has(Float) for item in (expr, *bounds)):
        # Binary input rounding must not create an apparent identity.
        return None
    with mp.workdps(42):
        func = lambdify(x_sym, expr, "mpmath")
        lo, hi = (
            mp.mpf(str(v.evalf(45))) if v.is_finite else (mp.inf if v > 0 else -mp.inf)
            for v in bounds
        )
        if lo == hi:
            return None
        # Tanh-sinh takes ends where the function is infinite, as log(sin(x)) is at both.
        # The second value uses two unequal parts, so it shares no node with the first.
        if mp.isfinite(lo) and mp.isfinite(hi):
            middle = lo + (hi - lo) * mp.mpf("0.37")
        elif mp.isfinite(lo):
            middle = lo + mp.mpf("1.37")
        else:
            middle = (hi if mp.isfinite(hi) else 0) - mp.mpf("1.37")
        first, err1 = mp.quad(func, [lo, hi], error=True, maxdegree=6)
        second, err2 = mp.quad(func, [lo, middle, hi], error=True, maxdegree=6)
        if not all(mp.isfinite(v) and not mp.im(v) for v in (first, second, err1, err2)):
            return None
        if not first or not math.isclose(float(first), reference, rel_tol=1e-9, abs_tol=0):
            return None
        if max(err1, err2, abs(first - second)) > abs(first) * mp.mpf("1e-28"):
            return None
        candidate = _product(first)
        if candidate is None and not products_only:
            candidate = mp.identify(first, constants=CONSTANTS, tol=mp.mpf("1e-25"), maxcoeff=1000)
        if not candidate or len(candidate) > 100:
            return None
        form = simplify(parse_input_to_solving(candidate))
        raw = sstr(form)
        if len(raw) > 40 or form.count_ops() > 9 or form.has(Float) or form.is_finite is not True:
            return None
        if abs(mp.mpf(str(form.evalf(42))) - first) > abs(first) * mp.mpf("1e-28"):
            return None
        return raw


def recognize_value(context, value, cancel=None):
    check_cancelled(cancel)
    if value is None or not math.isfinite(value) or value == 0:
        return None
    args = (context["resolved_func"], context["lower"], context["upper"], value)
    try:
        deadline = time.monotonic() + BUDGET_SECONDS
        found = run_isolated(
            _identify, args, timeout=BUDGET_SECONDS, cancel=cancel, deadline=deadline
        )
        if time.monotonic() > deadline:
            return None
    except CalculationCancelled:
        raise
    except Exception:
        # Identification is optional. Keep the numerical answer on any failure.
        return None
    check_cancelled(cancel)
    return found
