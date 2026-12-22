"""Conservative numerical identification for Auto results without a closed form."""

import math
import time

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

BUDGET_SECONDS = 2.0
CONSTANTS = ["pi", "sqrt(2)", "sqrt(3)", "sqrt(5)", "ln(2)", "ln(3)", "e"]


def _identify(text, lower, upper, reference):
    from mpmath import mp

    from solving import Float, Pow, lambdify, simplify, sstr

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
        first, err1 = mp.quad(func, [lo, hi], method="tanh-sinh", error=True, maxdegree=6)
        # Smooth algebraic endpoints for the independent Gaussian check.
        degrees = [p.exp.q for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1]
        degree = math.lcm(*degrees)
        if 1 < degree <= 6 and mp.isfinite(hi - lo):

            def mapped(t):
                left, right = t**degree, (1 - t) ** degree
                jac = degree * (t * (1 - t)) ** (degree - 1) / (left + right) ** 2
                return func((lo * right + hi * left) / (left + right)) * (hi - lo) * jac

            second, err2 = mp.quad(
                mapped, [0, mp.mpf("0.5"), 1], method="gauss-legendre", error=True, maxdegree=6
            )
        else:
            second, err2 = mp.quad(func, [lo, hi], method="gauss-legendre", error=True, maxdegree=6)
        if not mp.isfinite(second) or err2 > abs(first) * mp.mpf("1e-28"):
            # log(sin(x)) is infinite at both ends, which defeats the Gaussian rule.
            # Tanh-sinh on two unequal parts shares no node with the first value.
            middle = lo + (hi - lo) * mp.mpf("0.37") if mp.isfinite(hi - lo) else None
            if middle is None:
                middle = (lo if mp.isfinite(lo) else hi if mp.isfinite(hi) else 0) + (
                    -mp.mpf("1.37") if lo == -mp.inf else mp.mpf("1.37")
                )
            second, err2 = mp.quad(func, [lo, middle, hi], error=True, maxdegree=6)
        if not all(mp.isfinite(v) and not mp.im(v) for v in (first, second, err1, err2)):
            return None
        if not first or not math.isclose(float(first), reference, rel_tol=1e-9, abs_tol=0):
            return None
        if max(err1, err2, abs(first - second)) > abs(first) * mp.mpf("1e-28"):
            return None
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
