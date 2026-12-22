"""Conservative numerical identification for Auto results without a closed form."""

import math
import time

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

BUDGET_SECONDS = 2.0


# Small families of constants, tried one after another. Each search takes milliseconds.
FAMILIES = (
    ("1",),
    ("1", "pi"),
    ("1", "pi**2"),
    ("pi", "pi*sqrt(2)", "pi*sqrt(3)", "pi*sqrt(5)"),
    ("1", "log(2)", "log(3)", "log(5)", "log(7)"),
    ("pi*log(2)", "pi*log(3)", "pi*log(5)", "pi*log(7)"),
    ("1", "pi", "log(2)"),
    ("1", "sqrt(3)", "pi", "pi*sqrt(3)"),
    ("1", "sqrt(2)", "log(1+sqrt(2))", "sqrt(2)*log(1+sqrt(2))"),
    ("1", "sqrt(2)", "sqrt(3)", "sqrt(5)"),
    ("log(2)", "log(3)", "log(2+sqrt(3))"),
    ("pi*sqrt(3)", "log(2)", "log(3)", "1"),
    ("pi**2", "log(2)**2", "pi*log(2)"),
    ("pi**2", "log(2)*log(3)", "log(2)**2", "log(3)**2"),
    ("1", "sqrt(pi)", "e", "e**2"),
    ("Catalan", "pi*log(2)", "pi"),
    ("zeta(3)", "pi**2*log(2)", "log(2)**3", "pi**3"),
)
# Digits a match may rest on by chance, out of the 28 or more that are compared.
_CHANCE_DIGITS = 18


def closed_form(value):
    """A combination of known constants equal to ``value``, as text, or None.

    Call it inside ``mpmath.workdps(42)`` or more, with a value correct to 30
    digits. The coefficients allowed get smaller as a family gets longer, so
    that at least ten digits always speak against chance.
    """
    from mpmath import mp

    if abs(value) < mp.mpf(10) ** -30:
        return "0"
    if product := _product(value):
        return product
    names = {"mp": mp, "pi": mp.pi, "e": mp.e, "log": mp.log, "sqrt": mp.sqrt, "zeta": mp.zeta}
    for family in FAMILIES:
        constants = [
            mp.mpf(eval(name, {"__builtins__": {}}, {**names, "Catalan": mp.catalan}))
            for name in family
        ]
        limit = 10 ** (_CHANCE_DIGITS // (len(family) + 1))
        scale = max(1, abs(value))
        found = mp.pslq(
            [value, *constants], tol=scale * mp.mpf("1e-28"), maxcoeff=limit, maxsteps=5000
        )
        if not found or not found[0]:
            continue
        terms = [
            f"({-coefficient})/({found[0]})*{name}"
            for coefficient, name in zip(found[1:], family, strict=True)
            if coefficient
        ]
        if terms:
            return " + ".join(terms)
    return None


def _product(value):
    """pi^3/8 or sqrt(pi)/(2e): a product of powers of pi, e and small primes, or None."""
    from mpmath import mp

    names = ("pi", "e", "2", "3", "5", "7")
    if abs(abs(value) - 1) < mp.mpf(10) ** -30:
        return "1" if value > 0 else "-1"
    logs = [
        mp.log(abs(value)),
        mp.log(mp.pi),
        mp.mpf(1),
        *(mp.log(int(name)) for name in names[2:]),
    ]
    found = mp.pslq(logs, tol=mp.mpf("1e-28"), maxcoeff=60, maxsteps=10000)
    if not found or not found[0]:
        return None
    powers = [
        f"{name}**({-power}/{found[0]})"
        for name, power in zip(names, found[1:], strict=True)
        if power
    ]
    return ("-" if value < 0 else "") + ("*".join(powers) or "1")


def _exact_cuts(expr, lower, upper):
    """Where the integrand has a kink, a jump or a singular point inside the interval, exactly."""
    from numeric_methods import find_symbolic_singularities
    from special_points import candidate_points, kinks
    from step_functions import jump_points

    from solving import acos, asin

    lo, hi = (max(-100.0, min(100.0, float(v))) for v in (lower, upper))
    cuts = {}
    for found in (
        candidate_points(expr, lo, hi),
        kinks(expr, lo, hi, symbolic=True),
        jump_points(expr, lo, hi),
        # asin(u) and acos(u) turn back where u touches 1 or -1.
        *(
            find_symbolic_singularities(1 / (part.args[0] - end), lo, hi, symbolic=True)
            for part in expr.atoms(asin, acos)
            for end in (1, -1)
        ),
    ):
        for point in found:
            cuts.setdefault(round(float(point), 10), point)
    return [cuts[key] for key in sorted(cuts) if min(lo, hi) < key < max(lo, hi)]


def _two_sums(func, lo, hi, cuts):
    """Tanh-sinh on the pieces, and again with one more cut, so that no node is shared.

    It takes ends where the function is infinite, as log(sin(x)) is at both.
    """
    from mpmath import mp

    if mp.isfinite(lo) and mp.isfinite(hi):
        middle = lo + (hi - lo) * mp.mpf("0.37")
    elif mp.isfinite(lo):
        middle = lo + mp.mpf("1.37")
    else:
        middle = (hi if mp.isfinite(hi) else 0) - mp.mpf("1.37")
    other = sorted({*cuts, middle}, reverse=lo > hi)
    cuts = sorted(cuts, reverse=lo > hi)
    with mp.workdps(75):
        first, err1 = mp.quad(func, [lo, *cuts, hi], error=True, maxdegree=6)
        second, err2 = mp.quad(func, [lo, *other, hi], error=True, maxdegree=6)
    return first, second, err1, err2


def _periodic_integral(func, lo, hi):
    """Equal steps over whole periods, which converge faster than any other rule there; or None."""
    from mpmath import mp

    if not (mp.isfinite(lo) and mp.isfinite(hi)):
        return None
    length = hi - lo
    with mp.workdps(50):
        try:
            for share in ("0.137", "0.519", "0.873"):
                x = lo + length * mp.mpf(share)
                if abs(func(x + length) - func(x)) > mp.mpf(10) ** -40 * (1 + abs(func(x))):
                    return None
            sums, steps = [], 48
            offset = mp.mpf("0.21")
            while steps <= 1600:
                total = mp.fsum(func(lo + length * (k + offset) / steps) for k in range(steps))
                sums.append(total * length / steps)
                if len(sums) > 1 and abs(sums[-1] - sums[-2]) < mp.mpf(10) ** -36 * (
                    1 + abs(sums[-1])
                ):
                    return sums[-2], sums[-1]
                steps = steps * 2 + 1
        except Exception:
            return None
    return None


def _identify(text, lower, upper, reference):
    from mpmath import mp

    from solving import Float, lambdify, sstr

    expr = evaluate_symbolic_function(text)
    bounds = [parse_input_to_solving(s) for s in (lower, upper)]
    if any(item.has(Float) for item in (expr, *bounds)):
        # Binary input rounding must not create an apparent identity.
        return None
    # Near an end such as x = 1 in log(1/x) most digits cancel, so there are plenty.
    with mp.workdps(90):
        func = lambdify(x_sym, expr, "mpmath")
        lo, hi = (
            mp.mpf(str(v.evalf(95))) if v.is_finite else (mp.inf if v > 0 else -mp.inf)
            for v in bounds
        )
        if lo == hi:
            return None
        cuts = [mp.mpf(str(point.evalf(95))) for point in _exact_cuts(expr, *bounds)]
        if len(cuts) > 24:
            return None
        periodic = None if cuts else _periodic_integral(func, lo, hi)
        if periodic is not None:
            first, second, err1, err2 = *periodic, mp.mpf(0), mp.mpf(0)
        else:
            first, second, err1, err2 = _two_sums(func, lo, hi, cuts)
    with mp.workdps(42):
        if not all(mp.isfinite(v) and not mp.im(v) for v in (first, second, err1, err2)):
            return None
        if abs(reference) < 1e-12 and max(abs(first), abs(second)) < mp.mpf("1e-32"):
            return "0"
        if not first or not math.isclose(float(first), reference, rel_tol=1e-7, abs_tol=0):
            return None
        if max(err1, err2, abs(first - second)) > abs(first) * mp.mpf("1e-28"):
            return None
        candidate = closed_form(first)
        if not candidate:
            return None
        form = parse_input_to_solving(candidate)
        raw = sstr(form)
        if len(raw) > 90 or form.count_ops() > 24 or form.has(Float) or form.is_finite is not True:
            return None
        if abs(mp.mpf(str(form.evalf(42))) - first) > abs(first) * mp.mpf("1e-28"):
            return None
        return raw


def recognize_value(context, value, cancel=None):
    check_cancelled(cancel)
    if value is None or not math.isfinite(value):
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
