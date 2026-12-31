"""The Cauchy principal value of a definite integral that diverges at interior poles.

When the integrand has poles strictly inside a finite interval and is otherwise
integrable, the integral diverges, but the limit

    PV = lim_{ε→0+} (∫_a^{c-ε} f dx + ∫_{c+ε}^b f dx)

can still exist (1/x on [-1, 1] gives 0). It exists when f(c + t) + f(c - t)
stays integrable near t = 0 at every pole c, which the theorems in ``convergence``
decide: 1/x + 1/(10^36 |x|) has none, however small its second part looks. The value is computed numerically at 42 digits by
two quadrature methods: the regular pieces between the poles, plus
∫_0^δ (f(c + t) + f(c - t)) dt around each pole. A value both methods agree on
is then recognised as a rational combination of a few constants, or, for a
rational integrand, by SymPy's own principal_value() under a time limit. A principal value is never the value of
the integral: callers show it beside the Divergent result.
"""

from __future__ import annotations

import math
import time

import own_precision
from integral_analysis import MAX_POINTS
from integration_engine import CalculationCancelled

PV_SECONDS = 3.0
DIGITS = 42
# For telling a value of 0 from a very small one.
SURE_DIGITS = 90
# The two quadratures must agree this closely for the value to be shown.
SHOW_TOLERANCE = 1e-10
# ...and this closely for the value to be recognised as a closed form.
IDENTIFY_TOLERANCE = "1e-28"
ZERO = "1e-30"


def pv_poles(analysis: dict | None) -> list[str] | None:
    """The poles' texts when a principal value may exist, else None."""
    if not analysis or analysis.get("kind") != "definite":
        return None
    if analysis.get("gaps") or analysis.get("tails") or analysis.get("undetermined"):
        return None
    points = analysis.get("points") or []
    if len(points) >= MAX_POINTS:  # The analysis may have truncated the pole list.
        return None
    if any(point["kind"] not in ("pole", "bounded", "integrable") for point in points):
        return None
    poles = [point["text"] for point in points if point["kind"] == "pole"]
    return poles or None


def _others(analysis: dict) -> list[str]:
    return [point["text"] for point in analysis.get("points") or [] if point["kind"] != "pole"]


def compute_pv(
    func: str,
    lower: str,
    upper: str,
    poles: list[str],
    others: list[str] | tuple = (),
    digits: int = DIGITS,
) -> dict | None:
    """Run in the worker: {"raw", "value", "source"}, or None when there is no principal value."""
    from landmarks import divisions
    from mpmath import mp
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym

    from solving import Float, lambdify, simplify

    degree = 6 if digits == DIGITS else 8
    expr = evaluate_symbolic_function(func)
    a, b = parse_input_to_solving(lower), parse_input_to_solving(upper)
    if not (a.is_finite and b.is_finite) or a == b:
        return None
    sign = 1 if float(a) < float(b) else -1
    lo, hi = (a, b) if sign > 0 else (b, a)
    pole_exprs = sorted({parse_input_to_solving(text) for text in poles}, key=float)
    if not pole_exprs or any(not (float(lo) < float(c) < float(hi)) for c in pole_exprs):
        return None
    other_exprs = [parse_input_to_solving(text) for text in others]
    with mp.workdps(digits):
        function = lambdify(x_sym, expr, "mpmath")
        lo_f, hi_f = _mpf(lo, digits), _mpf(hi, digits)
        marks = sorted({float(p) for p in (lo, hi, *pole_exprs, *other_exprs) if lo <= p <= hi})
        pieces = []
        symmetric = []
        left = lo_f
        for pole in pole_exprs:
            c = _mpf(pole, digits)
            gap = min(abs(float(c) - m) for m in marks if m != float(c)) / 2
            delta = mp.mpf(gap)
            pair = _pair(function, pole)
            if not _exists(expr, pole, pair, max(1.0, abs(float(c)))):
                return None
            pieces.append((left, c - delta))
            symmetric.append((pair, delta))
            left = c + delta
        pieces.append((left, hi_f))
        narrow = divisions(expr, lo, hi)
        breaks = sorted([*(_mpf(p, digits) for p in other_exprs if lo < p < hi), *narrow])

        values = []
        for method in ("tanh-sinh", "gauss-legendre"):
            total = mp.mpf(0)
            for start, end in pieces:
                inner = [start, *(p for p in breaks if start < p < end), end]
                total += own_precision.quad(mp, function, inner, method=method, maxdegree=degree)
            for (pair, delta), pole in zip(symmetric, pole_exprs, strict=True):
                centre = float(pole)
                inner = sorted({abs(p - centre) for p in narrow if abs(p - centre) < delta} - {0.0})
                total += own_precision.quad(
                    mp, pair, [mp.mpf(0), *inner, delta], method=method, maxdegree=degree
                )
            if not mp.isfinite(total) or abs(mp.im(total)) > abs(total) * mp.mpf("1e-20") + mp.mpf(
                ZERO
            ):
                return None
            values.append(mp.re(total))
        first, second = values
        scale = max(abs(first), abs(second))
        if scale < mp.mpf(ZERO):
            # A small residual is not proof of cancellation. Verify odd symmetry
            # about the midpoint, including shifted poles such as tan on [0, pi].
            if simplify(expr + expr.subs(x_sym, a + b - x_sym)) == 0:
                return {"raw": "0", "value": 0.0, "source": "exact"}
            if digits < SURE_DIGITS:
                # Another cancellation: what is left at many more digits tells.
                return compute_pv(func, lower, upper, poles, others, digits=SURE_DIGITS)
            if scale < mp.mpf(10) ** (30 - digits):
                return {"raw": "0", "value": 0.0, "source": "exact"}
        if abs(first - second) > scale * SHOW_TOLERANCE:
            return None
        value = float(first) * sign
        if not math.isfinite(value) or value == 0:
            return None
        raw = None
        exact_input = not any(item.has(Float) for item in (expr, a, b))
        if exact_input and abs(first - second) <= scale * mp.mpf(IDENTIFY_TOLERANCE):
            raw = _identify(first * sign)
    return {"raw": raw, "value": value, "source": "exact" if raw else "numerical"}


def _mpf(value, digits):
    from mpmath import mp

    return mp.mpf(str(value.evalf(digits + 5)))


def _pair(function, pole):
    """t ↦ f(c + t) + f(c - t), evaluated with enough digits that c ± t stays exact."""
    from mpmath import mp

    centres = {}

    def pair(t):
        extra = 0 if t == 0 else max(0, int(-mp.log10(abs(t))) + 5)
        digits = mp.dps + extra
        with mp.workdps(digits):
            if digits not in centres:
                centres[digits] = _mpf(pole, digits)
            c = centres[digits]
            try:
                return function(c + t) + function(c - t)
            except ZeroDivisionError:
                return mp.mpf(0) if t == 0 else mp.inf

    return pair


def _exists(expr, pole, pair, scale) -> bool:
    """Whether f(c + t) + f(c - t) is integrable near t = 0: by a theorem, and by samples
    only for a formula whose numbers are of ordinary size."""
    from convergence import DIVERGES, decide
    from integral_analysis import _ordinary
    from parser_utils import x_sym

    from solving import Dummy

    t = Dummy("t", positive=True)
    verdict = decide(expr.subs(x_sym, pole + t) + expr.subs(x_sym, pole - t), t)
    if verdict is not None:
        return verdict != DIVERGES
    return _ordinary(expr) and _pair_integrable(pair, scale)


def _pair_integrable(pair, scale) -> bool:
    """f(c + t) + f(c - t) grows more slowly than 1/t near t = 0, at a few distances."""
    from integral_analysis import INTEGRABLE

    distances = (1e-4, 1e-6, 1e-8)
    sizes = []
    for h in distances:
        try:
            sizes.append(float(abs(pair(h * scale))))
        except Exception:
            return False
    if any(not math.isfinite(size) for size in sizes):
        return False
    if max(sizes) < 1e3 and sizes[-1] <= 1.5 * sizes[0] + 1:
        return True
    if min(sizes) == 0:
        return True
    orders = [
        math.log(sizes[i + 1] / sizes[i]) / math.log(distances[i] / distances[i + 1])
        for i in range(2)
    ]
    return max(orders) <= INTEGRABLE


# The closed forms a principal value is recognised in: rational combinations of
# these. A single integer-relation search (PSLQ) with small coefficients is fast
# (milliseconds) and, with 8 constants and coefficients up to MAX_COEFF, uses
# far fewer digits than the 28 the value is checked to, so a chance match is
# not plausible. (mpmath's identify() tries every subset and took about 2 s
# whenever nothing matched.)
BASIS = ("pi", "log(2)", "log(3)", "log(5)", "log(7)", "sqrt(2)", "sqrt(3)")
MAX_COEFF = 100


def _identify(value) -> str | None:
    from mpmath import mp
    from parser_utils import parse_input_to_solving

    from solving import Float, Integer, simplify, sstr

    basis = [parse_input_to_solving(text) for text in BASIS]
    numbers = [value, mp.mpf(1), *(mp.mpf(str(b.evalf(DIGITS + 5))) for b in basis)]
    try:
        relation = mp.pslq(
            numbers, tol=mp.mpf(IDENTIFY_TOLERANCE), maxcoeff=MAX_COEFF, maxsteps=4000
        )
    except Exception:
        return None
    if not relation or relation[0] == 0:
        return None
    lead, constant, *rest = relation
    combination = Integer(constant) + sum(Integer(c) * b for c, b in zip(rest, basis, strict=True))
    form = simplify(-combination / Integer(lead))
    raw = sstr(form)
    if len(raw) > 40 or form.count_ops() > 12 or form.has(Float) or form.is_finite is not True:
        return None
    if abs(mp.mpf(str(form.evalf(DIGITS))) - value) > abs(value) * mp.mpf(IDENTIFY_TOLERANCE):
        return None
    return raw


def exact_pv(func: str, lower: str, upper: str, value: float) -> str | None:
    """Run in the worker: SymPy's principal value when it matches the number.

    SymPy writes it with logarithms of negative numbers whose imaginary parts
    cancel; simplify() turns that into a real form.
    """
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym

    from solving import Float, I, Integral, expand, simplify, sstr

    expr = evaluate_symbolic_function(func)
    a, b = parse_input_to_solving(lower), parse_input_to_solving(upper)
    form = Integral(expr, (x_sym, a, b)).principal_value()
    if form.has(Integral) or form.has(Float) or form.is_finite is not True:
        return None
    form = simplify(expand(form))
    if form.has(I):
        return None
    number = complex(form.evalf(30))
    if abs(number.imag) > 1e-12 or not math.isclose(
        number.real, value, rel_tol=1e-9, abs_tol=1e-12
    ):
        return None
    raw = sstr(form)
    return raw if len(raw) <= 160 else None


def _rational(func: str) -> bool:
    """SymPy's principal_value() finishes quickly only for rational functions."""
    from parser_utils import evaluate_symbolic_function, x_sym

    try:
        return bool(evaluate_symbolic_function(func).is_rational_function(x_sym))
    except Exception:
        return False


def principal_value(
    context: dict, analysis: dict | None, cancel=None, timeout: float = PV_SECONDS
) -> dict | None:
    """The principal value for a calculator context, or None (also on timeout)."""
    from symbolic_service import run_isolated

    poles = pv_poles(analysis)
    if not poles:
        return None
    func, lower, upper = context["resolved_func"], context["lower"], context["upper"]
    deadline = time.monotonic() + timeout
    try:
        result = run_isolated(
            compute_pv,
            (func, lower, upper, poles, _others(analysis)),
            timeout=timeout,
            cancel=cancel,
            deadline=deadline,
        )
    except CalculationCancelled:
        raise
    except Exception:
        return None
    if result is None or result["raw"] is not None or not _rational(func):
        return result
    remaining = deadline - time.monotonic()
    if remaining > 0.2:
        try:
            raw = run_isolated(
                exact_pv,
                (func, lower, upper, result["value"]),
                timeout=remaining,
                cancel=cancel,
                deadline=deadline,
            )
        except CalculationCancelled:
            raise
        except Exception:
            raw = None
        if raw:
            result = {"raw": raw, "value": result["value"], "source": "exact"}
    return result
