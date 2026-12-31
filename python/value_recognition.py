"""Conservative numerical identification for Auto results without a closed form."""

import math
import re
import time
from fractions import Fraction

import own_precision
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
    ("1", "pi**2", "log(2)", "log(2)**2"),
    ("pi**3", "pi*log(2)**2"),
    ("pi**3*log(2)", "pi*log(2)**3", "pi*zeta(3)"),
    ("1", "pi**2", "zeta(3)"),
    ("Catalan", "pi*log(2)", "pi**2"),
    ("pi**2", "pi*sqrt(3)*log(2)", "pi*sqrt(3)*log(3)"),
    ("1", "pi", "pi*coth(pi)"),
    ("EulerGamma/pi", "log(2)/pi", "log(pi)/pi"),
    ("log(2)", "log(pi)", "log(Glaisher)", "EulerGamma"),
    ("im(polylog(3,1+I))", "pi**3", "pi*log(2)**2", "Catalan*log(2)"),
    ("pi*besselj(0,1)", "pi*besselj(1,1)"),
    ("pi*besseli(0,1)", "pi*besseli(1,1)"),
    ("pi*besselj(0,2)", "pi*besselj(1,2)"),
    ("pi*besseli(0,2)", "pi*besseli(1,2)"),
    ("1", "log(2)", "log(pi)"),
    ("1", "EulerGamma", "log(2)", "log(pi)"),
    ("pi*log(2)", "pi*log(pi)", "pi*log(gamma(1/4))"),
    ("pi*sqrt(3)*log(2)", "pi*sqrt(3)*log(3)", "pi*sqrt(3)*log(pi)", "pi*sqrt(3)*log(gamma(1/3))"),
    ("pi**2", "pi**2*sqrt(3)", "log(2)*log(1+sqrt(3))", "log(2)**2"),
)
# Powers of one of these sets make a product such as gamma(1/4)^2/(2*sqrt(2*pi)).
PRODUCTS = (
    ("pi", "e", "2", "3", "5", "7"),
    ("pi", "2", "3", "gamma(1/4)"),
    ("pi", "2", "3", "gamma(1/3)"),
    ("pi", "2", "cosh(pi/2)"),
    ("pi", "2", "sinh(pi)"),
    ("pi", "2", "exp(pi)"),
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
    for family in FAMILIES:
        constants = [_number(name) for name in family]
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
    return _function_of_root(value)


def _number(name):
    """The value of one of the names above, at the working precision."""
    from mpmath import mp

    names = {"pi": mp.pi, "e": mp.e, "Catalan": mp.catalan, "EulerGamma": mp.euler}
    names |= {"Glaisher": mp.glaisher, "I": mp.j}
    calls = {"log": mp.log, "sqrt": mp.sqrt, "zeta": mp.zeta, "gamma": mp.gamma}
    calls |= {"sinh": mp.sinh, "cosh": mp.cosh, "coth": mp.coth, "exp": mp.exp}
    calls |= {"besselj": mp.besselj, "besseli": mp.besseli}
    calls |= {"polylog": mp.polylog, "im": mp.im}
    # 1/3 has to be divided at the working precision.
    exact = re.sub(r"(\d+)/(\d+)", r"(mpf(\1)/\2)", name)
    return mp.mpf(eval(exact, {"__builtins__": {}}, {**names, **calls, "mpf": mp.mpf}))


# The multiples c of c*log(t), c*atan(t), pi*c*log(t) and pi*c*atan(t), simplest first.
_MULTIPLES = tuple(
    Fraction(top, bottom)
    for top, bottom in (
        *((1, 1), (1, 2), (2, 1), (1, 3), (1, 4), (3, 1), (4, 1)),
        *((2, 3), (3, 2), (3, 4), (4, 3), (1, 5), (1, 6)),
    )
)
_ROOT_SIZE = 3000


def _function_of_root(value):
    """c*log(t) or c*atan(t), also times pi or a small root, with t or t^2 the root of a
    small quadratic.

    pi*log(1 + sqrt(2))/2 is one, and so is 4*pi*atan(1/sqrt(golden ratio)). The three
    coefficients hold about 10 digits and there are about 100 trials, against 28 digits compared.
    """
    from mpmath import mp

    best = None
    sign = "-" if value < 0 else ""
    scales = (("", mp.mpf(1)), ("pi*", mp.pi), ("sqrt(2)*", mp.sqrt(2)), ("sqrt(3)*", mp.sqrt(3)))
    for scale, factor in scales:
        for multiple in _MULTIPLES:
            angle = abs(value) / factor * multiple.denominator / multiple.numerator
            shapes = [("log({})", mp.exp(angle))] if angle < 12 else []
            if angle < mp.pi / 2:
                shapes.append(("atan(sqrt({}))", mp.tan(angle) ** 2))
            for shape, root in shapes:
                found = _quadratic(root)
                if found is None:
                    continue
                size, text = found
                if best is None or size < best[0]:
                    best = (size, f"{sign}({multiple})*{scale}{shape.format(text)}")
    return None if best is None else best[1]


def _quadratic(root):
    """(size, text) of the small quadratic, or linear, equation that ``root`` solves, or None."""
    from mpmath import mp

    scale = max(1, abs(root)) ** 2
    found = mp.pslq(
        [mp.mpf(1), root, root**2],
        tol=scale * mp.mpf("1e-28"),
        maxcoeff=_ROOT_SIZE,
        maxsteps=2000,
    )
    if not found or not (found[1] or found[2]):
        return None
    c, b, a = found
    size = abs(a) + abs(b) + abs(c)
    if not a:
        return size, f"({-c})/({b})"
    inside = b * b - 4 * a * c
    if inside < 0:
        return None
    side = "+" if abs(2 * a * root + b - mp.sqrt(inside)) < abs(2 * a * root + b) else "-"
    return size, f"(({-b}) {side} sqrt({inside}))/({2 * a})"


def read_form(text):
    """The text of ``closed_form`` as an expression; it may name functions a user cannot type."""
    from solving import E, S, sympify

    return sympify(text, locals={"e": E, "Glaisher": S.Glaisher})


def _product(value):
    """pi^3/8 or sqrt(pi)/(2e): a product of powers of the constants in PRODUCTS, or None."""
    for names in PRODUCTS:
        if found := _product_of(value, names):
            return found
    return None


def _product_of(value, names):
    from mpmath import mp

    if abs(abs(value) - 1) < mp.mpf(10) ** -30:
        return "1" if value > 0 else "-1"
    logs = [
        mp.log(abs(value)),
        *(mp.log(_number(name)) for name in names),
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

    It takes ends where the function is infinite, as log(sin(x)) is at both. A wave that
    fades, as cos(x)/cosh(x), needs more nodes, so a second try has four times as many.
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
        for degree in (6, 8):
            first, err1 = own_precision.quad(
                mp, func, [lo, *cuts, hi], error=True, maxdegree=degree
            )
            second, err2 = own_precision.quad(
                mp, func, [lo, *other, hi], error=True, maxdegree=degree
            )
            if max(err1, err2, abs(first - second)) < abs(first) * mp.mpf("1e-30"):
                break
    return first, second, err1, err2


def _area(func, lo, hi, cuts):
    """The integral of |f| to a digit or two."""
    from mpmath import mp

    middle = [
        (a + b) / 2 for a, b in zip([lo, *cuts], [*cuts, hi], strict=True) if mp.isfinite(a + b)
    ]
    places = sorted({lo, *cuts, *middle, hi}, reverse=lo > hi)
    with mp.workdps(20):
        try:
            return abs(own_precision.quad(mp, lambda x: abs(func(x)), places, maxdegree=5))
        except Exception:
            return None


def _cancels(func, lo, hi) -> bool:
    """Whether f is odd about the middle, or changes its sign from one half to the other, or
    does so within each half or quarter: then the integral is exactly 0."""
    from mpmath import mp

    if mp.isinf(lo) != mp.isinf(hi):
        return False
    whole = (None, None) if mp.isinf(lo) else (lo, hi)
    shares = [mp.mpf(k) / 13 + mp.mpf("0.0173") for k in range(6)]

    def opposite(one, two):
        first, second = func(one), func(two)
        return abs(first + second) <= mp.mpf(10) ** -70 * (abs(first) + abs(second))

    def odd(left, right):
        if left is None:
            return all(opposite(3 * share, -3 * share) for share in shares)
        length = right - left
        return all(opposite(left + length * s, right - length * s) for s in shares) or all(
            opposite(left + length * s, left + length * (s + mp.mpf(1) / 2)) for s in shares
        )

    with mp.workdps(90):
        try:
            if odd(*whole):
                return True
            if whole[0] is None:
                return False
            for parts in (2, 3, 4):
                step = (hi - lo) / parts
                if all(odd(lo + k * step, lo + (k + 1) * step) for k in range(parts)):
                    return True
        except Exception:
            return False
    return False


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


def _rational_integral(expr, lo, hi):
    """The integral of a rational function from its poles, or None when that does not apply.

    Each simple pole z with residue r gives r*log(x - z). The path x - z keeps to one half
    of the plane, so the principal logarithm has no jump. Poles near the line cost the
    quadrature its digits, but not this sum.
    """
    from mpmath import mp

    from solving import Poly

    if not expr.is_rational_function(x_sym) or not expr.has(x_sym):
        return None
    top, bottom = (Poly(part, x_sym) for part in expr.cancel().as_numer_denom())
    if top.degree() >= bottom.degree() or not 1 <= bottom.degree() <= 40:
        return None
    if not all(c.is_Rational for part in (top, bottom) for c in part.all_coeffs()):
        return None
    if bottom.gcd(bottom.diff()).degree():
        return None
    endless = mp.isinf(lo) or mp.isinf(hi)
    if (endless and bottom.degree() - top.degree() < 2) or bottom.count_roots(
        *(None if mp.isinf(end) else _fraction(end) for end in (min(lo, hi), max(lo, hi)))
    ):
        return None
    with mp.workdps(75):
        p, q, slope = (
            [mp.mpf(int(c.p)) / int(c.q) for c in part.all_coeffs()]
            for part in (top, bottom, bottom.diff())
        )
        total = mp.mpc(0)
        for pole in mp.polyroots(q, maxsteps=300, extraprec=300):
            weight = mp.polyval(p, pole) / mp.polyval(slope, pole)
            total += weight * (_far_log(hi, pole) - _far_log(lo, pole))
        return total.real if abs(total.imag) < mp.mpf(10) ** -45 * (1 + abs(total)) else None


def _fraction(number):
    from solving import Rational

    return Rational(str(number))


def _far_log(end, pole):
    """log(end - pole); at an infinite end only its angle, as the residues add up to 0."""
    from mpmath import mp

    if not mp.isinf(end):
        return mp.log(end - pole)
    if end > 0:
        return mp.mpc(0)
    # Far to the left, x - z lies just above the negative axis for a pole z below the line.
    return mp.mpc(0, mp.pi if mp.im(pole) < 0 else -mp.pi)


def _identify(text, lower, upper, reference):
    from landmarks import divisions
    from mpmath import mp

    from solving import Float, factor_terms, lambdify, sstr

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
        # A narrow peak between the nodes of both sums would leave them agreeing on 0 or 1.
        narrow = [mp.mpf(place) for place in divisions(expr, *(float(end) for end in (lo, hi)))]
        if len(narrow) > 60:
            return None
        cuts = sorted({*cuts, *narrow})
        periodic = None if cuts else _periodic_integral(func, lo, hi)
        whole = None if periodic else _rational_integral(expr, lo, hi)
        if whole is not None:
            first, second, err1, err2 = whole, whole, mp.mpf(0), mp.mpf(0)
        elif periodic is not None:
            first, second, err1, err2 = *periodic, mp.mpf(0), mp.mpf(0)
        else:
            first, second, err1, err2 = _two_sums(func, lo, hi, cuts)
    with mp.workdps(42):
        if not all(mp.isfinite(v) and not mp.im(v) for v in (first, second, err1, err2)):
            return None
        if max(abs(first), abs(second)) < mp.mpf("1e-28"):
            # 0 only beside areas that are far larger and cancel, not beside exp(-81).
            size = _area(func, lo, hi, cuts)
            if size and max(abs(first), abs(second)) < size * mp.mpf("1e-28"):
                # exp(cos(x))*cos(30*x) over a period is 2*10^-41, so there has to be a reason.
                return "0" if _cancels(func, lo, hi) else None
        if not first or not math.isclose(float(first), reference, rel_tol=1e-7, abs_tol=0):
            return None
        if max(err1, err2, abs(first - second)) > abs(first) * mp.mpf("1e-28"):
            return None
        candidate = closed_form(first)
        if not candidate:
            return None
        form = read_form(candidate)
        # pi*(log(2)/2 - log(gamma(1/4))) is shorter than the same terms written out.
        form = min(form, factor_terms(form), key=lambda shape: shape.count_ops())
        raw = sstr(form)
        if len(raw) > 90 or form.count_ops() > 24 or form.has(Float) or form.is_finite is False:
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
