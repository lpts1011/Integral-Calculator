"""What can be said about an integral before any engine runs, without Qt.

``analyze`` reports the points of the interval where the integrand is not
continuous and how it behaves there, the parts of the interval where it is not
real, how it behaves at an infinite limit, whether the integral converges,
and any symmetry or period that applies. Auto and Complex Mode use the report
to decide a divergent integral at once and to give an odd integrand on a
symmetric interval the value 0; the result view shows it as plain sentences.

Whether a point or an infinite limit is harmless is decided by the module convergence.
At a point that SymPy cannot name, an exact power is read from values very close to it.
Anything else is "unclear", and then verification.settle confirms an answer before it is
shown.
"""

from __future__ import annotations

import math

ANALYSIS_SECONDS = 2.0
# Exponents of growth: at least POLE is a pole, at most INTEGRABLE is integrable.
POLE = 0.98
INTEGRABLE = 0.9
# Decay at an infinite limit: faster than this converges, slower diverges.
TAIL_CONVERGES = 1.5
MAX_POINTS = 12
DIGITS = 30
# A zero that is only known as a number has this many.
ROOT_DIGITS = 260
# Zeros are looked for as numbers closely this far out, and with growing steps beyond.
WINDOW = 50.0
# Samples say something about a formula only when its numbers are of ordinary size:
# 1/(x^2 + 10^12) begins to fall long after the last sample.
ORDINARY = 1000
# For the set of points where the integrand is continuous.
DOMAIN_SECONDS = 0.8


def analyze(context: dict[str, str], *, cancel=None, timeout: float = ANALYSIS_SECONDS):
    """The report for a calculator context, or None when it cannot be made in time."""
    from symbolic_service import run_isolated

    args = (context["resolved_func"], context.get("lower", ""), context.get("upper", ""))
    try:
        return run_isolated(analyze_bounds, args, timeout=timeout, cancel=cancel)
    except Exception as exc:
        from integration_engine import CalculationCancelled

        if isinstance(exc, CalculationCancelled):
            raise
    # Out of time. A pole must not be overlooked for that: tan(10x) has 16 on [0, 5], and
    # the first one is enough.
    try:
        return run_isolated(first_pole, args, timeout=max(timeout, ANALYSIS_SECONDS), cancel=cancel)
    except Exception as exc:
        if isinstance(exc, CalculationCancelled):
            raise
        return None


def first_pole(func: str, lower: str, upper: str) -> dict | None:
    """A report with the first pole that is found by numbers alone, or None."""
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving

    from solving import oo

    expr = evaluate_symbolic_function(func)
    if not str(lower).strip() or not str(upper).strip():
        return None
    lo, hi = sorted((parse_input_to_solving(end) for end in (lower, upper)), key=_sort_key)
    report = {**_empty_report(), "undetermined": True}
    function = _numeric(expr)
    for point in _numeric_points(expr, lo, hi, []):
        found = _classify(expr, function, point, lo, hi)
        if found["kind"] == "pole":
            return {**report, "points": [found], "pole_inside": True, "convergence": "divergent"}
    for end, sign in ((hi, 1), (lo, -1)):
        if end in (oo, -oo) and _tail_kind(expr, function, end, sign) == "divergent":
            tail = {"end": "∞" if sign > 0 else "-∞", "kind": "divergent"}
            return {**report, "tails": [tail], "convergence": "divergent"}
    return report


def _empty_report() -> dict:
    return {
        "kind": "definite",
        "points": [],
        "gaps": [],
        "tails": [],
        "convergence": "unknown",
        "pole_inside": False,
        "symmetry": None,
        "zero_by_symmetry": False,
        "period": None,
        "periods": None,
    }


def analyze_bounds(func: str, lower: str, upper: str) -> dict:
    """The report for ``func`` on [lower, upper]; both limits empty for an antiderivative."""
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving

    expr = evaluate_symbolic_function(func)
    if not str(lower).strip() or not str(upper).strip():
        return {"kind": "indefinite", "domain": _domain(expr)}
    a, b = parse_input_to_solving(lower), parse_input_to_solving(upper)
    lo, hi = sorted((a, b), key=_sort_key)
    report = _empty_report()
    if lo == hi:
        report["convergence"] = "convergent"
        return report
    function = _numeric(expr)
    _points_and_gaps(expr, function, lo, hi, report)
    _tails(expr, function, lo, hi, report)
    _decide(report)
    _symmetry(expr, function, a, b, report)
    _period(expr, lo, hi, report)
    return report


def analyze_points(expr, lower, upper) -> list | None:
    """The points inside the interval where a quadrature has to divide it, exact where they
    can be named; None when endless steps make a division useless."""
    from special_points import kinks
    from step_functions import jump_points

    lo, hi = sorted((lower, upper), key=_sort_key)
    report: dict = {"points": [], "gaps": []}
    named: list = []
    _points_and_gaps(expr, _numeric(expr), lo, hi, report, named)
    window = [max(_sort_key(lo), -100.0), min(_sort_key(hi), 100.0)]
    if window[0] < window[1]:
        named += kinks(expr, *window, symbolic=True)
        jumps = list(jump_points(expr, *window))
        if len(jumps) > 40:
            return None
        named += jumps
    named += _peaks(expr)
    named += _centres(expr)
    inside = {}
    for point in named:
        value = float(point)
        if _sort_key(lo) < value < _sort_key(hi):
            inside.setdefault(round(value, 12), point)
    return list(inside.values())


def _peaks(expr) -> list:
    """Where exp(-10^10 (x - 1/3)^2) and the like are largest: a sample misses them."""
    from parser_utils import x_sym

    from solving import cancel, exp, real_roots

    found = []
    for wave in expr.atoms(exp):
        try:
            top = cancel(wave.args[0].diff(x_sym)).as_numer_denom()[0].as_poly(x_sym)
            if top is not None and 1 <= top.degree() <= 4 and top.get_domain().is_Exact:
                found += real_roots(top)
        except Exception:
            continue
    return found[:8]


def _centres(expr) -> list:
    """The centres of what is narrow (landmarks); its width shows from there by itself."""
    from landmarks import landmarks
    from parser_utils import as_fractions

    from solving import Float

    return [as_fractions(Float(centre)) for centre, width in landmarks(expr) if width < 0.1]


def _is_less(first, second) -> bool:
    """first < second, exactly: a pole 10^-20 inside a limit is not at the limit."""
    from solving import oo

    if first in (oo, -oo) or second in (oo, -oo) or first == second:
        return bool(first == -oo or second == oo) and first != second
    from formatting import sure_value

    difference = second - first
    if difference.is_Rational:
        return bool(difference > 0)
    # None: no digit tells ln(2e) - ln(2) from 1, so they are the same number.
    value = sure_value(difference)
    return value is not None and bool(value > 0)


def _sort_key(value):
    from solving import oo

    if value == oo:
        return math.inf
    if value == -oo:
        return -math.inf
    return float(value)


def _numeric(expr):
    import mpmath
    from parser_utils import x_sym

    from solving import lambdify

    mpmath.mp.dps = DIGITS
    return lambdify(x_sym, expr, "mpmath")


def _size(function, point) -> float | None:
    """|f(point)|, or None where it cannot be evaluated; inf for an infinite value."""
    import mpmath

    try:
        value = mpmath.mpc(function(mpmath.mpf(point)))
    except ZeroDivisionError:
        return math.inf
    except Exception:
        return None
    size = abs(value)
    if mpmath.isnan(size):
        return None
    if mpmath.isinf(size):
        return math.inf
    return size


# Points of the finite part of the interval.


def _points_and_gaps(expr, function, lo, hi, report, named=None):
    from numeric_methods import is_too_long_to_solve
    from parser_utils import x_sym
    from time_limits import time_limit

    from solving import FiniteSet, Interval, Union, sign
    from solving.calculus.util import continuous_domain

    # sign() is bounded; the real odd roots written as Abs(u)**(1/q)*sign(u) are
    # judged by their Abs part, which SymPy can analyse.
    try:
        if is_too_long_to_solve(expr):
            raise NotImplementedError  # tan(x)^2017 would be expanded.
        with time_limit(DOMAIN_SECONDS, nested=True) as limit:
            domain = continuous_domain(expr.replace(sign, lambda _arg: 1), x_sym, Interval(lo, hi))
        if limit.reached:
            raise NotImplementedError  # The roots of a cubic in x^2, for example.
        missing = Interval(lo, hi) - domain
        parts = missing.args if isinstance(missing, Union) else (missing,)
        points, gaps = [], []
        for part in parts:
            if isinstance(part, FiniteSet):
                points.extend(point for point in part if point.is_finite)
            elif part.measure > 0:
                gaps.append(_interval_text(part))
                # The integrand is undefined beyond the gap's ends; judge the ends.
                points.extend(end for end in part.boundary if end.is_finite and lo < end < hi)
    except Exception:
        # No set of points in general; what can be found one by one is still judged.
        report["undetermined"] = True
        gaps, points = [], []
        if lo.is_finite and hi.is_finite:
            points = _candidates(expr, lo, hi)
    report["gaps"].extend(gaps)
    # A place with 28 digits says nothing about distances of 1e-100, so it is found again.
    rounded = [point for point in points if point.has(_float_type())]
    points = [point for point in points if point not in rounded]
    points += _numeric_points(expr, lo, hi, points)
    exact = [float(point) for point in points]
    for point in rounded:
        near = 1e-9 * max(1.0, abs(float(point)))
        if all(abs(float(point) - place) > near for place in exact):
            points.append(point)
    if len(points) > MAX_POINTS:
        report["undetermined"] = True
    points = sorted(set(points), key=_sort_key)
    if named is not None:
        named.extend(points)
        return
    for point in points[:MAX_POINTS]:
        report["points"].append(_classify(expr, function, point, lo, hi))


def _candidates(expr, lo, hi) -> list:
    from special_points import candidate_points

    try:
        found = candidate_points(expr, float(lo), float(hi))
    except Exception:
        return []  # Three real roots written with complex cube roots, for example.
    return [point for point in found if point.is_real is not False]


def _numeric_points(expr, lo, hi, known) -> list:
    """Zeros of denominators, of arguments of logarithms and the like that no formula gave,
    such as that of x^2 - cos(x), as numbers with ROOT_DIGITS digits."""
    import own_precision
    from parser_utils import x_sym

    import calengine as np
    from solving import Abs, Float, Pow, cos, cot, csc, lambdify, log, sec, sin, tan

    mpmath = own_precision.context(70)
    sources = set()
    known = [float(point) for point in known]
    for part in expr.atoms(Pow, log, tan, sec, cot, csc):
        inside = part.args[0]
        if not inside.has(x_sym):
            continue
        if isinstance(part, (tan, sec)):
            sources.add(cos(inside))
        elif isinstance(part, (cot, csc)):
            sources.add(sin(inside))
        elif isinstance(part, log) or not part.exp.is_number or part.exp.is_negative:
            sources.add(inside)
    if not sources or lo == hi:
        return []
    found = []
    for end in (lo, hi):
        new = end.is_finite and all(abs(float(end) - k) > 1e-12 for k in known)
        if new and any(source.subs(x_sym, end) == 0 for source in sources):
            known.append(float(end))
            found.append(end)
    nodes = _search_nodes(_sort_key(lo), _sort_key(hi))
    left, right = float(nodes[0]), float(nodes[-1])
    for source in {part.replace(Abs, lambda inside: inside) for part in sources}:
        if source.is_polynomial(x_sym) and source.as_poly(x_sym).degree() <= 2:
            continue
        try:
            rough = lambdify(x_sym, source, "numpy")
            exact = own_precision.function(x_sym, source, 70)
            with np.errstate(all="ignore"):
                values = np.asarray(rough(nodes), dtype=complex) * np.ones(len(nodes))
        except Exception:
            continue
        real = np.where(np.abs(values.imag) < 1e-12, values.real, np.nan)
        starts = [
            (nodes[i], nodes[i + 1], False)
            for i in range(len(nodes) - 1)
            if real[i] * real[i + 1] < 0
        ]
        size = np.abs(real)
        starts += [
            (nodes[i - 1], nodes[i + 1], True)
            for i in range(1, len(nodes) - 1)
            if size[i] < size[i - 1] and size[i] < size[i + 1] and real[i - 1] * real[i + 1] > 0
        ]
        slope = None
        for a, b, touches in starts[:60]:
            try:
                if touches:
                    slope = slope or own_precision.function(x_sym, source.diff(x_sym), 70)
                equation = slope if touches else exact
                root = mpmath.findroot(equation, (a, b), solver="anderson", tol=1e-120)
                if not a <= root <= b or abs(exact(root)) > mpmath.mpf(10) ** -45:
                    continue
                root = _refined(source, slope if touches else None, root)
                if root is None:
                    continue
            except Exception:
                continue
            c = float(root)
            if left < c < right and all(abs(c - k) > 1e-8 * max(1, abs(c)) for k in known):
                known.append(c)
                found.append(Float(root, ROOT_DIGITS))
    return found


def _refined(source, slope, root) -> str | None:
    """A zero with 70 digits to ROOT_DIGITS digits by Newton's rule, as text."""
    import own_precision
    from parser_utils import x_sym

    mpmath = own_precision.context(ROOT_DIGITS + 20)
    equation = source if slope is None else source.diff(x_sym)
    function = own_precision.function(x_sym, equation, ROOT_DIGITS + 20)
    derivative = own_precision.function(x_sym, equation.diff(x_sym), ROOT_DIGITS + 20)
    place = mpmath.mpf(root)
    for _ in range(4):
        place -= function(place) / derivative(place)
    if abs(place - mpmath.mpf(root)) > mpmath.mpf(10) ** -40:
        return None
    return mpmath.nstr(place, ROOT_DIGITS + 5)


def _search_nodes(lo, hi):
    """Where zeros are looked for: the whole of a finite interval, closely where that is
    possible; and out to 10^9 towards infinity, with steps that grow."""
    import calengine as np

    left = lo if math.isfinite(lo) else (hi if math.isfinite(hi) else 0.0) - 2 * WINDOW
    right = hi if math.isfinite(hi) else (lo if math.isfinite(lo) else 0.0) + 2 * WINDOW
    count = min(20000, max(1200, int((right - left) * 24)))
    # Off the ends, and off the middle, where a zero is found by symmetry.
    parts = [np.linspace(left, right, count + 2)[1:-1] + (right - left) * 1.37e-5 * 1200 / count]
    far = np.geomspace(0.05, 1e9, 6000)
    if not math.isfinite(hi):
        parts.append(right + far)
    if not math.isfinite(lo):
        parts.insert(0, left - far[::-1])
    return np.concatenate(parts)


def _near(expr, point, side, h):
    """The integrand in the distance h from the point, or from infinity with dx = dh/h^2."""
    from parser_utils import x_sym

    from solving import oo

    if point in (oo, -oo):
        return expr.subs(x_sym, side / h) / h**2
    return expr.subs(x_sym, point + side * h)


def _sampled_power(expr, point, side) -> float | None:
    """p when |f| is like h^p, read at distances from 1e-100 to 1e-480; None when it is
    not a plain power there."""
    import own_precision
    from parser_utils import x_sym

    rounded = point.has(_float_type())
    digits = ROOT_DIGITS if rounded else 1000
    if not _is_elementary(expr):
        digits = 100  # The gamma function at 1000 digits takes seconds.
    mpmath = own_precision.context(digits)
    try:
        function = own_precision.function(x_sym, expr, digits)
        c = mpmath.mpf(str(point.evalf(digits)))
        # Very close, where 1/h is larger than any other term, however small its factor.
        steps = (100, 130, 160) if rounded else (240, 320, 400, 480)
        if digits == 100:
            steps = (12, 22, 32, 42)
        sizes = [abs(function(c + side * mpmath.mpf(10) ** -k)) for k in steps]
        if not all(size and mpmath.isfinite(size) for size in sizes):
            return None
        powers = [
            float(mpmath.log10(sizes[i] / sizes[i + 1]) / (steps[i + 1] - steps[i]))
            for i in range(len(sizes) - 1)
        ]
    except Exception:
        return None
    if max(powers) - min(powers) > 1e-5:
        # log(h)/h, for example: larger than 1/h all the way.
        return -1.0 if max(powers) <= -1 else None
    # -0.9999999 is integrable and -1 is not. At a simple zero the next term is 1e-30.
    return -1.0 if abs(powers[-1] + 1) < 1e-13 else powers[-1]


def _float_type():
    from solving import Float

    return Float


def _side_kind(expr, function, point, side):
    """(kind, order) on one side of a point."""
    from convergence import CONVERGES, DIVERGES, WAVES, _endless_waves, decide
    from parser_utils import x_sym

    from solving import Dummy

    c = float(point)
    h = Dummy("h", positive=True)
    if _waves_too_fast(_near(expr, point, side, h), h):
        # One value of sin(exp(1/x)) near 0 takes more digits than there is time for.
        verdict = decide(_near(expr, point, side, h), h)
        return {DIVERGES: "pole", WAVES: "conditional"}.get(verdict, "unclear"), None
    kind, order = growth(function, c, side)
    if kind == "outside":
        return kind, None
    ordinary = _ordinary(expr)
    exact = not (point.is_Float or _implicit(point))
    # First the theorems: beside x = 12, exp(-x^2)/(x - 12) is 10^-63/h, which no sample shows.
    verdict = decide(_near(expr, point, side, h), h) if exact else None
    power = _sampled_power(expr, point, side)
    if verdict is None and _endless_waves(_near(expr, point, side, h), h):
        # Samples of a wave are chance: atan(x^(1/3)*sin(1/x))/x^2 has areas that cancel. The
        # areas are looked at instead, as at infinity, where dx is du/u^2.
        tail = _tail_by_periods(_near(expr, point, side, 1 / x_sym) / x_sym**2, 1)
        return {"divergent": "pole", "convergent": "integrable"}.get(tail, "unclear"), None
    if verdict is None and power is not None:
        if power <= -1:
            return "pole", -power
        if power < 0:
            return "integrable", -power
        return ("bounded", None) if _steady(expr, point, side) else ("unclear", None)
    if verdict is None and kind == "bounded" and _steady(expr, point, side):
        return "bounded", None
    # A power is named only where the integrand is one: 1/(x ln(x)^2) is not.
    order = None if power is None or power >= 0 else -power
    if verdict == DIVERGES:
        return "pole", order
    if verdict == WAVES:
        return "conditional", None
    if verdict == CONVERGES:
        return ("bounded", None) if kind == "bounded" else ("integrable", order)
    if kind == "pole" or not ordinary:
        kind = "unclear"
    return kind, order


def _is_elementary(expr) -> bool:
    from formatting import ELEMENTARY_FUNCTIONS

    from solving import Function

    return all(type(part).__name__ in ELEMENTARY_FUNCTIONS for part in expr.atoms(Function))


def _ordinary(expr) -> bool:
    """Whether samples at ordinary distances can show how the formula behaves."""
    sizes = [abs(number) for number in expr.atoms(_number_type()) if number != 0]
    return all(size <= ORDINARY and size * ORDINARY >= 1 for size in sizes)


def _number_type():
    from solving import Number

    return Number


def _waves_too_fast(local, h) -> bool:
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    for wave in local.atoms(TrigonometricFunction):
        size = abs(wave.args[0].evalf(5, subs={h: 1e-4}))
        if size.is_infinite or (size.is_number and size > 10**60):
            return True
    return False


def _implicit(point) -> bool:
    """A root that is only named, not written out: algebra with it does not simplify."""
    from solving import CRootOf

    return point.has(CRootOf)


def _classify(expr, function, point, lo, hi) -> dict:
    from solving import sstr

    c = float(point)
    ranks = ("bounded", "integrable", "conditional", "unclear", "pole")
    worst = None
    for side, inside in ((-1, _is_less(lo, point)), (1, _is_less(point, hi))):
        if not inside:
            continue
        kind, order = _side_kind(expr, function, point, side)
        if kind != "outside" and (worst is None or ranks.index(kind) > ranks.index(worst[0])):
            worst = kind, order
    kind, order = worst or ("bounded", None)
    text = sstr(point.evalf(12)) if point.is_Float else sstr(point)
    entry = {"text": text, "x": c, "kind": kind}
    # exp(1/x) grows faster than every power, and the page reads strict JSON.
    if order is not None and math.isfinite(order):
        entry["order"] = round(order, 10)
    return entry


def _steady(expr, point, side) -> bool:
    """Whether |f| hardly changes towards the point, down to a distance of 1e-480: a hole or
    a jump. 1 + exp(-144)/x is not steady."""
    import own_precision
    from parser_utils import x_sym

    if point.is_Float:
        return False
    try:
        digits, places = (
            (1000, (6, 24, 160, 480)) if _is_elementary(expr) else (100, (6, 12, 24, 40))
        )
        mpmath = own_precision.context(digits)
        function = own_precision.function(x_sym, expr, digits)
        c = mpmath.mpf(str(point.evalf(digits)))
        sizes = [abs(function(c + side * mpmath.mpf(10) ** -k)) for k in places]
        if not all(mpmath.isfinite(size) for size in sizes):
            return False
        return max(sizes) - min(sizes) <= mpmath.mpf("1e-2") * max(sizes)
    except Exception:
        return False


def growth(function, c, side):
    """How |f| behaves on one side of c: bounded, integrable, unclear or pole."""
    import mpmath

    distances = (1e-4, 1e-6, 1e-8)
    sizes = [_size(function, c + side * h * max(1.0, abs(c))) for h in distances]
    if all(size is None for size in sizes):
        return "outside", None
    if any(size is None for size in sizes):
        return "unclear", None
    if any(size == 0 for size in sizes):
        return ("bounded", None) if max(sizes) < 1e3 else ("unclear", None)
    if any(size == math.inf for size in sizes):
        return "pole", math.inf
    if max(sizes) < 1e3 and sizes[-1] <= 1.5 * sizes[0] + 1:
        return "bounded", None
    if min(sizes) == 0:
        return "bounded", None
    orders = [
        float(mpmath.log(sizes[i + 1] / sizes[i])) / math.log(distances[i] / distances[i + 1])
        for i in range(2)
    ]
    order = min(orders)
    if order >= POLE:
        return "pole", order
    if max(orders) <= INTEGRABLE:
        return ("integrable" if order > 0.02 else "bounded"), max(orders)
    return "unclear", order


# Infinite limits.


def _tails(expr, function, lo, hi, report):
    from solving import oo

    for end, sign in ((hi, 1), (lo, -1)):
        if end in (oo, -oo):
            kind = _tail_kind(expr, function, end, sign)
            report["tails"].append({"end": "∞" if sign > 0 else "-∞", "kind": kind})


def _tail_kind(expr, function, end, sign):
    from convergence import decide
    from parser_utils import x_sym
    from symbolic_methods import _waves_run_away

    from solving import Dummy, exp
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    h = Dummy("h", positive=True)
    verdict = decide(_near(expr, end, sign, h), h)
    if verdict is not None:
        return verdict
    if _waves_run_away(expr, 0.0, sign * math.inf):
        return "unclear"
    if not _ordinary(expr):
        return "unclear"
    if expr.atoms(TrigonometricFunction):
        # Peaks between samples would be missed, as in exp(-x^2*sin(x)^2).
        return _tail_by_periods(expr, sign)
    # Resolve slow exponentials before estimating a decay rate from the envelope.
    scale = 1.0
    for wave in expr.atoms(exp):
        rate = wave.args[0].diff(x_sym)
        if rate.is_number and rate.is_real and rate.is_nonzero:
            scale = max(scale, min(1e12, 1 / abs(float(rate))))
    return _tail(function, sign, scale)


def _tail_by_periods(expr, sign):
    """The areas over single periods far out: like n^-p, they decide for an integrand that
    keeps its sign. For what no theorem in ``convergence`` covers, and only where the areas
    are clearly on one side of 1/n."""
    import own_precision
    from landmarks import crowded, divisions
    from parser_utils import x_sym

    from solving import pi
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    rates = {wave.args[0].diff(x_sym) for wave in expr.atoms(TrigonometricFunction)}
    if not all(rate.is_number and rate.is_nonzero and (rate / pi).is_real for rate in rates):
        return "unclear"
    slowest = min(abs(rate) for rate in rates)
    if not all((rate / slowest).is_Rational for rate in rates):
        return "unclear"
    count = math.lcm(*(int((rate / slowest).q) for rate in rates))
    if count * max(abs(float(rate / slowest)) for rate in rates) > 60:
        return "unclear"  # Too many waves in a period to be sure that each is seen.
    function = own_precision.function(x_sym, expr, 20)
    areas = []
    try:
        mpmath = own_precision.context(20)
        period = 2 * mpmath.pi * count / mpmath.mpf(str(slowest.evalf(30)))
        for turns in (64, 256, 1024, 4096):
            ends = sorted(sign * period * (turns + k) for k in (0, 1))
            if crowded(expr, *map(float, ends)):
                return "unclear"
            # The peaks of 1/cosh(x*sin(x)) become ever narrower.
            inner = [mpmath.mpf(place) for place in divisions(expr, *map(float, ends))]
            found = []
            for shares in _UNEVEN:
                pieces = sorted({*ends, *(ends[0] + period * share for share in shares), *inner})
                values = [
                    mpmath.quad(function, pair, maxdegree=8)
                    for pair in zip(pieces, pieces[1:], strict=False)
                ]
                signs = {bool(value > 0) for value in values if value}
                if len(signs) > 1:
                    return "unclear"
                found.append(abs(sum(values)))
            # A peak that is still unseen changes one of them, or both alike with luck only.
            if abs(found[0] - found[1]) > 1e-3 * max(found):
                return "unclear"
            areas.append(found[0])
        if not all(areas):
            return "convergent" if areas[-1] == 0 else "unclear"
        orders = [float(mpmath.log(areas[i] / areas[i + 1]) / mpmath.log(4)) for i in range(3)]
    except Exception:
        return "unclear"
    return _verdict_of_orders(orders, _denominator(expr))


# No wave can have whole turns in all of these pieces.
_UNEVEN = (
    (0.1131, 0.2417, 0.3829, 0.5207, 0.6593, 0.7871, 0.8937),
    (0.0713, 0.1789, 0.2903, 0.4019, 0.4987, 0.6101, 0.7207, 0.8311, 0.9293),
)


def _denominator(expr) -> int:
    """The powers in the formula are whole multiples of 1 over this."""
    from solving import Pow

    return math.lcm(1, *(int(part.exp.q) for part in expr.atoms(Pow) if part.exp.is_Rational))


def _verdict_of_orders(orders, denominator):
    """p from three measured orders of n^-p. The steps between them have to shrink as those of
    a power do: with a logarithm, as in 1/(n sqrt(ln n)), they hardly shrink, and the order says
    nothing near 1. Then p is a multiple of 1/(2 denominator), so it is 1 or a step away."""
    first, second = orders[1] - orders[0], orders[2] - orders[1]
    if abs(second) > max(0.6 * abs(first), 1e-7):
        return "convergent" if min(orders) > 1.5 else "unclear"
    doubt = 2 * abs(second) + 1e-6
    away = orders[2] - 1
    if doubt > 1 / (8 * denominator):
        return "unclear"
    if away > doubt and away > 1 / (4 * denominator):
        return "convergent"
    return "divergent" if away < 1 / (8 * denominator) else "unclear"


def _tail(function, sign, scale=1.0):
    scales = (scale * 1e4, scale * 1e6, scale * 1e8)
    envelopes = []
    for scale in scales:
        samples = []
        for k in range(24):
            size = _signed(function, sign * scale * (1 + k / 37))
            if size is None:
                return "unclear"
            samples.append(size)
        envelopes.append(max(abs(s) for s in samples))
    if envelopes[-1] == 0:
        return "convergent"
    if min(envelopes) == 0:
        return "unclear"
    orders = [
        math.log(envelopes[i] / envelopes[i + 1]) / math.log(scales[i + 1] / scales[i])
        for i in range(2)
    ]
    if min(orders) >= TAIL_CONVERGES:
        return "convergent"

    return "unclear"


def _signed(function, point):
    import mpmath

    try:
        value = mpmath.mpc(function(mpmath.mpf(point)))
    except Exception:
        return None
    if not mpmath.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return None
    return float(value.real) if abs(value.real) > 1e-300 else 0.0


def _decide(report):
    kinds = [point["kind"] for point in report["points"]]
    tails = [tail["kind"] for tail in report["tails"]]
    report["pole_inside"] = "pole" in kinds
    if "pole" in kinds or "divergent" in tails:
        report["convergence"] = "divergent"
    elif report.get("undetermined") or report["gaps"] or "unclear" in kinds or "unclear" in tails:
        report["convergence"] = "unknown"
    else:
        report["convergence"] = "convergent"


# Symmetry and period.


def _symmetry(expr, function, a, b, report):
    from parser_utils import x_sym

    from solving import oo, simplify

    if a != -b:
        return
    reach = 5.0 if b in (oo, -oo) else min(5.0, abs(float(b)))
    samples = [reach * t for t in (0.137, 0.291, 0.418, 0.553, 0.689, 0.811, 0.937)]
    for kind, sign in (("odd", 1), ("even", -1)):
        if all(_matches(function, t, sign) for t in samples):
            # x + exp(-10000 x^2) is odd at every sample. Only a proof counts.
            mirrored = expr.subs(x_sym, -x_sym)
            try:
                proved = mirrored == -sign * expr or simplify(mirrored + sign * expr) == 0
            except Exception:
                proved = False
            if proved:
                report["symmetry"] = kind
                break
    if report["symmetry"] != "odd" or b in (oo, -oo) or report["convergence"] != "convergent":
        return
    report["zero_by_symmetry"] = True


def _matches(function, t, sign):
    """f(-t) = -f(t) (sign 1) or f(-t) = f(t) (sign -1), at 30 digits."""
    import mpmath

    try:
        left, right = mpmath.mpc(function(mpmath.mpf(-t))), mpmath.mpc(function(mpmath.mpf(t)))
    except Exception:
        return False
    if not (mpmath.isfinite(left) and mpmath.isfinite(right)):
        return False
    return abs(left + sign * right) <= mpmath.mpf(10) ** -20 * (1 + abs(right))


def common_period(expr):
    """A period of a formula that uses x only inside sin(k*x + c) and the like, or None.

    SymPy's own search simplifies the formula first, which takes half a minute
    for sin(64*x)^2.
    """
    from parser_utils import x_sym

    from solving import Dummy, cot, pi, tan
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    periods, hidden = [], {}
    for wave in expr.atoms(TrigonometricFunction):
        rate = wave.args[0].diff(x_sym)
        if rate == 0 or rate.has(x_sym) or not rate.is_real:
            continue
        periods.append((pi if isinstance(wave, (tan, cot)) else 2 * pi) / abs(rate))
        hidden[wave] = Dummy()
    if not periods or expr.xreplace(hidden).has(x_sym):
        return None
    ratios = [each / periods[0] for each in periods]
    if not all(ratio.is_Rational for ratio in ratios):
        return None
    numerator = math.lcm(*(int(ratio.p) for ratio in ratios))
    denominator = math.gcd(*(int(ratio.q) for ratio in ratios))
    period = periods[0] * numerator / denominator
    # sin(x)^2 and |sin(x)| repeat after half the period of sin(x).
    half = period / 2
    return half if expr.subs(x_sym, x_sym + half) == expr else period


def _period(expr, lo, hi, report):
    from solving import nsimplify, oo, sstr

    try:
        period = common_period(expr)
    except Exception:
        return
    if period is None or not period.is_positive:
        return
    report["period"] = sstr(period)
    if lo in (oo, -oo) or hi in (oo, -oo):
        return
    ratio = nsimplify((hi - lo) / period)
    if ratio.is_Integer and ratio >= 1:
        report["periods"] = int(ratio)


# The domain of an antiderivative, and readable sets.


def _domain(expr):
    from numeric_methods import is_too_long_to_solve
    from parser_utils import x_sym

    from solving import S
    from solving.calculus.util import continuous_domain

    try:
        if is_too_long_to_solve(expr):
            return None
        domain = continuous_domain(expr, x_sym, S.Reals)
    except Exception:
        return None
    if domain == S.Reals:
        return None
    return _set_text(domain)


def _set_text(value):
    from solving import Interval, Union

    parts = value.args if isinstance(value, Union) else (value,)
    if not all(isinstance(part, Interval) for part in parts) or len(parts) > 6:
        return None
    return " ∪ ".join(_interval_text(part) for part in parts)


def _interval_text(part):
    from solving import oo, sstr

    def end(value):
        if value == oo:
            return "∞"
        if value == -oo:
            return "-∞"
        return sstr(value)

    left = "(" if part.left_open else "["
    right = ")" if part.right_open else "]"
    return f"{left}{end(part.start)}, {end(part.end)}{right}"


# Sentences for the result view.


def analysis_lines(report) -> list[dict[str, str]]:
    """The report as short sentences, each with a class: warning, ok or plain."""
    if not report:
        return []
    if report.get("kind") == "indefinite":
        domain = report.get("domain")
        if not domain:
            return []
        return [
            _line(
                f"The integrand is continuous on {_pretty(domain)}. "
                "The antiderivative holds on each of these intervals, "
                "with its own constant on each."
            )
        ]
    lines = []
    for point in report.get("points", []):
        where = f"x = {_pretty(point['text'])}"
        kind = point["kind"]
        if kind == "pole":
            # 1/(x ln(x)) grows more slowly than 1/x, and still has no finite area.
            order = point.get("order")
            reason = (
                "the integrand grows at least like 1/|x − c|"
                if order and order >= 1
                else "the area beside it grows without bound"
            )
            lines.append(
                _line(f"Pole at {where}: {reason}, so the integral diverges there.", "warning")
            )
        elif kind == "conditional":
            lines.append(
                _line(
                    f"Near {where} the integrand oscillates ever faster, and the areas of its "
                    "waves shrink to zero. The integral converges there by Dirichlet’s test."
                )
            )
        elif kind == "integrable":
            order = point.get("order")
            growth = f" (it grows like |x − c|^−{order:.10g})" if order and order < 1 else ""
            lines.append(
                _line(f"Integrable singularity at {where}{growth}: the area near it is finite.")
            )
        elif kind == "bounded":
            lines.append(
                _line(
                    f"The integrand is undefined or jumps at {where} but stays bounded, "
                    "which does not change the integral."
                )
            )
        else:
            lines.append(
                _line(
                    f"Local growth near {where} alone does not establish convergence or divergence."
                )
            )
    for gap in report.get("gaps", []):
        lines.append(_line(f"The integrand is not real on {_pretty(gap)}.", "warning"))
    for tail in report.get("tails", []):
        end = f"x → {tail['end']}"
        sentence = {
            "convergent": f"As {end} the integrand decays fast enough: that end converges.",
            "divergent": f"As {end} the integrand decays too slowly for a finite area: "
            "the integral diverges.",
            "conditional": f"As {end} the integrand oscillates and the areas of its waves shrink "
            "to zero: that end converges by Dirichlet’s test.",
            "unclear": f"As {end} the integrand decays too slowly or oscillates to decide "
            "from its size alone.",
        }[tail["kind"]]
        lines.append(_line(sentence, "warning" if tail["kind"] == "divergent" else "plain"))
    if not any(report.get(key) for key in ("points", "gaps", "tails", "undetermined")):
        lines.append(_line("The integrand is continuous on the whole interval.", "ok"))
    symmetry = report.get("symmetry")
    if symmetry == "odd":
        if report.get("zero_by_symmetry"):
            lines.append(
                _line(
                    "Odd integrand, f(−x) = −f(x), on an interval symmetric about 0: "
                    "the two halves cancel and the integral is 0.",
                    "ok",
                )
            )
        else:
            lines.append(
                _line(
                    "Odd integrand on an interval symmetric about 0. The halves cancel only "
                    "when each half converges on its own."
                )
            )
    elif symmetry == "even":
        lines.append(
            _line(
                "Even integrand, f(−x) = f(x), on an interval symmetric about 0: "
                "the integral is twice the integral from 0 to the upper limit."
            )
        )
    if report.get("period"):
        period = _pretty(report["period"])
        count = report.get("periods")
        if count:
            span = "one full period" if count == 1 else f"{count} full periods"
            lines.append(
                _line(
                    f"Periodic with period {period}. The interval covers {span}, so the "
                    f"integral is {'' if count == 1 else f'{count} times '}"
                    "the integral over any one period."
                )
            )
        else:
            lines.append(_line(f"Periodic with period {period}."))
    ordered = [line for line in lines if line["class"] == "warning"]
    ordered += [line for line in lines if line["class"] != "warning"]
    return ordered


def _line(text, kind="plain"):
    return {"text": text, "class": kind}


def _pretty(text):
    return (
        str(text)
        .replace("**", "^")
        .replace("*", "·")
        .replace("sqrt", "√")
        .replace("pi", "π")
        .replace("-", "−")
    )


__all__ = ["ANALYSIS_SECONDS", "analysis_lines", "analyze", "analyze_bounds"]
