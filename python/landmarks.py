"""Where a formula has something narrow, and how narrow it is, read from the formula itself.

exp(-(10^6 x - 123457)^2) is 0 at every sample that a quadrature would take, 1/(1 + 10^18 x^2)
nearly so. Two rules that miss the same peak agree with each other, and so does a wrong
antiderivative that was tested beside it. But what stands inside, here 10^6 x - 123457, is an
ordinary function, large and not narrow. So the places are looked for there:

- exp(g) has a peak where g is largest, as wide as g takes to fall by 1;
- a negative or broken power or a logarithm of g changes where |g| is smallest, over the
  distance in which it doubles;
- 1 + exp(g), tanh(g), atan(g), erf(g) change where g = 0, over a distance 1/|g'|;
- g^n with a large n is exp(n log g), and max(a, b) has a tent or a gap where a - b is largest.

Roots of polynomials are found by algebra, anywhere on the line. All others are looked for as
numbers in the interval of the question.
"""

from __future__ import annotations

import contextlib
import math
from functools import lru_cache

MOST = 120
MOST_DEGREE = 24
LARGE_POWER = 40
# Without limits a formula is looked at from -WINDOW to WINDOW.
WINDOW = 60.0
SAMPLES = 4001


def landmarks(expr, lower=None, upper=None) -> tuple[tuple[float, float], ...]:
    """(centre, width) of what is narrow in ``expr`` between the limits, in x."""
    lo = -math.inf if lower is None else float(lower)
    hi = math.inf if upper is None else float(upper)
    lo, hi = sorted((lo, hi))
    if lo == hi:
        return ()
    return _landmarks(expr, lo, hi)[0]


def crowded(expr, lower, upper) -> bool:
    """Whether there are more narrow places than are listed, so that any rule that divides
    there still misses some: 1 + 10^3 exp(10^6 (cos(20 x) - 1)) up to 1000."""
    lo, hi = sorted((float(lower), float(upper)))
    return lo < hi and _landmarks(expr, lo, hi)[1]


@lru_cache(maxsize=512)
def _landmarks(expr, lo, hi):
    from parser_utils import as_fractions, x_sym

    from solving import Float

    if expr.has(Float):
        # 0.878 has to be the same place wherever it stands.
        expr = as_fractions(expr)
    found: dict = {}

    def add(centre, width):
        if math.isfinite(centre) and math.isfinite(width) and width > 0:
            found.setdefault((float(f"{centre:.12g}"), float(f"{width:.2g}")), (centre, width))

    x = _real()
    search = _Search(x, lo, hi)
    for kind, inside in _insides(expr.xreplace({x_sym: x}), x):
        with contextlib.suppress(Exception):
            if kind == "peak":
                _peaks(inside, x, add) or search.peaks(inside, add)
                search.ends(inside, add)
            if kind in ("peak", "change"):
                _changes(inside, x, add) or search.changes(inside, add)
            if kind == "tent":
                search.tents(inside, add)
            if kind == "valley":
                _roots_beside(inside, x, add) or search.valleys(inside, add)
    ordered = sorted(found.values(), key=lambda item: item[1])
    # Broad waves are no trouble for any rule, however many there are.
    length = search.right - search.left
    many = search.cut or len(ordered) > MOST
    narrow = bool(ordered) and ordered[0][1] < length / max(MOST, len(ordered)) / 20
    return tuple(ordered[:MOST]), many and narrow


def _insides(expr, x):
    """(kind, g) for every function of g in which something can be narrow."""
    from solving import (
        Function,
        Max,
        Min,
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

    changes = (tanh, coth, sech, csch, cosh, sinh, atan, asinh, erf, erfc)
    for part in expr.atoms(Function, Pow, Max, Min):
        if not part.has(x):
            continue
        inside = part.args[0]
        if isinstance(part, (Max, Min)):
            for i, one in enumerate(part.args):
                for other in part.args[i + 1 :]:
                    yield "tent", one - other
            continue
        if isinstance(part, exp):
            yield "peak", inside
        elif isinstance(part, Pow) and not part.base.has(x):
            yield "peak", part.exp * log(part.base)
        elif isinstance(part, Pow) and part.exp.is_Integer and part.exp >= LARGE_POWER:
            yield "peak", part.exp * log(part.base**2) / 2
        elif isinstance(part, changes):
            yield "change", inside
        elif isinstance(part, log) or (
            isinstance(part, Pow) and (part.exp.is_negative or not part.exp.is_Integer)
        ):
            yield "valley", inside


# By algebra: polynomials.


def _roots(expr, x) -> list | None:
    """(root, how often) for the roots of a polynomial, or of a fraction's upper part. None
    when it is neither."""
    import own_precision

    from solving import cos, sin, together

    # Waves of size 1 in a polynomial, as in 1/(x^2 + 10^12 + sin(x)), are left out of it.
    calm = expr.replace(lambda part: isinstance(part, (sin, cos)) and part.has(x), lambda _w: 0)
    try:
        top = together(calm).as_numer_denom()[0].as_poly(x)
        if top is None or not top.get_domain().is_Exact:
            return None
        if top.degree() < 1:
            return [] if calm == expr else None
        if top.degree() > MOST_DEGREE:
            return None
        mpmath = own_precision.context(60)
        found = []
        for part, times in top.sqf_list()[1]:
            values = [mpmath.mpf(str(c.evalf(55))) for c in part.all_coeffs()]
            found += [
                (root, times) for root in mpmath.polyroots(values, maxsteps=200, extraprec=300)
            ]
        return found if calm == expr else (found or None)
    except Exception:
        return None


def _real_roots(expr, x) -> list | None:
    found = _roots(expr, x)
    if found is None:
        return None
    return [
        (root.real, times) for root, times in found if abs(root.imag) <= 1e-22 * (1 + abs(root))
    ]


def _peaks(exponent, x, add) -> bool:
    from solving import floor

    if exponent.has(floor):
        return False
    slope = exponent.diff(x)
    if not slope.has(x):
        return True
    roots = _real_roots(slope, x)
    if roots is None or exponent.atoms() and _has_waves(exponent, x):
        return False
    for centre, _times in roots:
        width = _fall(_function(exponent, x), centre)
        if width:
            add(float(centre), width)
    return True


def _changes(inside, x, add) -> bool:
    roots = _real_roots(inside, x)
    if roots is None or _has_waves(inside, x):
        return False
    slope = _function(inside.diff(x), x)
    for centre, _times in roots:
        size = _size(slope, centre)
        if size:
            add(float(centre), 1 / size)
    return True


def _roots_beside(base, x, add) -> bool:
    roots = _roots(base, x)
    if roots is None:
        return False
    for root, _times in roots:
        if abs(root.imag) > 1e-22 * (1 + abs(root)):
            add(float(root.real), abs(float(root.imag)))
    # A wave can still make a valley of its own: 1.001 + cos(x).
    return not _has_waves(base, x)


def _has_waves(expr, x) -> bool:
    from solving import cos, sin

    return any(part.has(x) for part in expr.atoms(sin, cos))


def _function(expr, x):
    import own_precision

    return own_precision.function(x, expr, 60)


def _size(function, place) -> float:
    try:
        size = abs(function(place))
        return float(size) if math.isfinite(float(size)) else 0.0
    except Exception:
        return 0.0


def _fall(function, centre, by=1.0) -> float | None:
    """How far from its top ``centre`` a function has fallen by ``by``, or None."""
    return _reach(lambda place: function(centre) - function(place) >= by, centre)


def _reach(passed, centre, sides=(1, -1)) -> float | None:
    """The smallest distance, to a tenth, at which ``passed`` holds on one side."""
    import own_precision

    best, centre = None, own_precision.context(60).mpf(centre)
    for side in sides:
        low, high = -60.0, 12.0  # Powers of ten.
        try:
            if not passed(centre + side * 10.0**high):
                high = next(
                    (k for k in (3.0, 1.0, 0.0, -1.0, -2.0) if passed(centre + side * 10.0**k)),
                    None,
                )
                if high is None:
                    continue
            while high - low > 0.05:
                middle = (low + high) / 2
                if passed(centre + side * _ten(middle)):
                    high = middle
                else:
                    low = middle
        except Exception:
            continue
        width = 10.0**high
        best = width if best is None else min(best, width)
    return best


def _ten(power):
    import own_precision

    return own_precision.context(60).mpf(10) ** power


# As numbers: everything else.


def _crossing(mpmath, function, left, right, sign):
    """Where a function changes its sign between two places, to about 40 digits. The secant
    takes ten values for a zero, or for a pole with 1/f. Halving takes 130 and finds a jump."""

    def straight(place):
        value = function(place)
        return mpmath.sign(value) / mpmath.cbrt(abs(value))  # tan(x)^3 at its poles

    for form in (function, lambda place: 1 / function(place), straight):
        with contextlib.suppress(Exception):
            found = _by_secants(mpmath, form, left, right, sign)
            if found is not None:
                return found
    for _ in range(130):
        middle = (left + right) / 2
        if mpmath.sign(function(middle)) == sign:
            left = middle
        else:
            right = middle
    return right


def _by_secants(mpmath, function, left, right, sign):
    # A few halvings first, so that the function is nearly straight.
    for _ in range(3):
        middle = (left + right) / 2
        if mpmath.sign(function(middle)) == sign:
            left = middle
        else:
            right = middle
    one, other = left, right
    first, second = function(one), function(other)
    tiny = mpmath.mpf(10) ** -42 * (1 + abs(left))
    for _ in range(12):
        if first == second:
            return None
        place = other - second * (other - one) / (second - first)
        if not left <= place <= right:
            return None
        one, first, other, second = other, second, place, function(place)
        if second == 0 or abs(other - one) < tiny:
            sides = (mpmath.sign(function(other + k * 100 * tiny)) for k in (-1, 1))
            return other if tuple(sides) == (sign, -sign) else None
    return None


@lru_cache(maxsize=1)
def _real():
    """One variable for all, so that what is known about a formula is found again. It is real:
    otherwise the slope of |x| is written with re and im."""
    from solving import Dummy

    return Dummy("x", real=True)


# The candidates for one antiderivative share most of their parts.
_KNOWN_ZEROS: dict = {}
_MOST_KNOWN = 256


class _Search:
    """Places in the interval where an ordinary function g is largest, smallest or 0."""

    def __init__(self, x, lo, hi):
        import calengine as np

        self.x = x
        ends = [end for end in (lo, hi) if math.isfinite(end)]
        self.sides = [(end, 1 if end == lo else -1) for end in ends]
        left = lo if math.isfinite(lo) else (ends[0] if ends else 0.0) - WINDOW
        right = hi if math.isfinite(hi) else (ends[-1] if ends else 0.0) + WINDOW
        nodes = np.linspace(left, right, SAMPLES)
        if math.isfinite(hi) is False and lo > -math.inf:
            nodes = np.concatenate([nodes, right + np.geomspace(1.0, 1e6, 600)])
        # Off the middle and the ends, where a symmetry could hide something.
        self.nodes = nodes[:-1] + np.diff(nodes) * 0.382
        self.left, self.right = left, float(nodes[-1])
        self.cut = False

    def _values(self, expr):
        import calengine as np
        from solving import lambdify

        with np.errstate(all="ignore"):
            values = np.asarray(lambdify(self.x, expr, "numpy")(self.nodes), dtype=complex)
        values = values * np.ones(len(self.nodes))
        return np.where(np.abs(values.imag) <= 1e-9 * np.abs(values), values.real, np.nan)

    def _zeros(self, expr):
        """Where a function changes its sign, to about 40 digits."""
        key = expr, self.left, self.right
        if key not in _KNOWN_ZEROS:
            if len(_KNOWN_ZEROS) >= _MOST_KNOWN:
                _KNOWN_ZEROS.clear()
            _KNOWN_ZEROS[key] = self._found_zeros(expr)
        places, cut = _KNOWN_ZEROS[key]
        self.cut |= cut
        return places

    def _found_zeros(self, expr):
        import own_precision

        import calengine as np

        mpmath = own_precision.context(60)
        try:
            values = self._values(expr)
            function = _function(expr, self.x)
        except Exception:
            return [], False
        signs = np.sign(values)
        changes = np.flatnonzero(signs[:-1] * signs[1:] < 0)
        cut = len(changes) > 2 * MOST or self._too_fast(expr)
        places = [mpmath.mpf(float(x)) for x in self.nodes[np.flatnonzero(signs == 0)][:MOST]]
        for i in changes[: 2 * MOST]:
            left, right = mpmath.mpf(float(self.nodes[i])), mpmath.mpf(float(self.nodes[i + 1]))
            try:
                right = _crossing(mpmath, function, left, right, signs[i])
            except Exception:
                continue
            places.append(right)
        return places, cut

    def _too_fast(self, expr) -> bool:
        """Whether a wave turns too often for the nodes to follow it."""
        from solving import cos, sin

        for wave in expr.atoms(sin, cos):
            rate = wave.args[0].diff(self.x)
            if rate.is_number and abs(float(rate)) * (self.right - self.left) > SAMPLES:
                return True
        return False

    def _slope(self, expr):
        """The derivative between the jumps of floor(x)."""
        from solving import Dummy, ceiling, floor

        steps = {part: Dummy("step", real=True) for part in expr.atoms(floor, ceiling)}
        back = {mark: part for part, mark in steps.items()}
        return expr.xreplace(steps).diff(self.x).xreplace(back)

    def tents(self, inside, add):
        """max(0, 1 - 10^6 |x - 1/3|) is not 0 over a short distance only."""
        import own_precision

        sign = own_precision.context(60).sign
        function = _function(inside, self.x)
        for centre in self._zeros(self._slope(inside)):
            try:
                side = sign(function(centre))
            except Exception:
                continue
            width = _reach(lambda place, s=side: sign(function(place)) != s, centre)
            if side and width:
                add(float(centre), width)

    def peaks(self, exponent, add):
        function = _function(exponent, self.x)
        for centre in self._zeros(self._slope(exponent)):
            width = _fall(function, centre)
            if width:
                add(float(centre), width)

    def ends(self, exponent, add):
        """exp(-10^6 x) from 0 is largest at the limit itself."""
        function = _function(exponent, self.x)
        for end, side in self.sides:
            width = _reach(lambda place, e=end: function(e) - function(place) >= 1, end, (side,))
            if width:
                add(end, width)

    def corners(self, inside) -> list:
        """Where |g|, sign(g) and sqrt(g) have a corner, a jump or a vertical slope: zeros of
        g, also those where it only touches 0."""
        function = _function(inside, self.x)
        touching = [c for c in self._zeros(self._slope(inside)) if _size(function, c) < 1e-30]
        return [*self._zeros(inside), *touching]

    def changes(self, inside, add):
        slope = _function(self._slope(inside), self.x)
        for centre in self._zeros(inside):
            size = _size(slope, centre)
            if size:
                add(float(centre), 1 / size)

    def valleys(self, base, add):
        function = _function(base, self.x)
        for centre in self._zeros(self._slope(base)):
            depth = _size(function, centre)
            if depth > 1e-30:  # Less is 0, with the rounding of its place.
                width = _reach(lambda place, d=depth: _size(function, place) >= 2 * d, centre)
                if width:
                    add(float(centre), width)


def corners(expr, lower, upper) -> list:
    """Points between the limits where a formula is not smooth, with 60 digits."""
    from parser_utils import x_sym

    from solving import Abs, Pow, log, sign

    x = _real()
    search = _Search(x, float(lower), float(upper))
    found = []
    for part in expr.xreplace({x_sym: x}).atoms(Abs, sign, Pow, log):
        broken = not isinstance(part, Pow) or (part.exp.is_number and not part.exp.is_Integer)
        if broken and part.args[0].has(x):
            found += search.corners(part.args[0])
    apart: list = []
    for place in sorted(found):
        if search.left < place < search.right and (not apart or place - apart[-1] > 1e-12):
            apart.append(place)
    return apart


# What the rules ask.

# How far from the centre a quadrature divides: near the peak finely, then ever wider.
_NEAR = (0.0, 0.25, 1.0, 3.0, 6.0)


def divisions(expr, lower, upper) -> list[float]:
    """Points of (lower, upper) between which the formula is smooth on its own scale."""
    lo, hi = sorted((float(lower), float(upper)))
    if lo == hi:
        return []
    length = hi - lo
    points = set()
    marks = landmarks(expr, lo, hi)
    for centre, width in marks:
        if width >= length / 8 or not lo - 40 * width < centre < hi + 40 * width:
            continue
        near = min((abs(centre - end) for end in (lo, hi) if math.isfinite(end)), default=0.0)
        if not math.isfinite(length) and 0.05 <= width <= 20 and near <= 20:
            continue  # The rules for endless intervals look there anyway.
        steps = list(_NEAR)
        # The tail of 1/(1 + x^2) is long, so the steps grow until they leave the interval.
        reach = min(length, 1e12 * width) if math.isfinite(length) else 1e6 * width
        while len(marks) <= 6 and steps[-1] * width < reach and len(steps) < 24:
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
    """Points at which a wrong formula shows: beside each centre, on both sides. Only for
    what is narrow or far away, because ordinary points see the rest."""
    found: list[float] = []
    for expr in exprs:
        for centre, width in landmarks(expr):
            if width > 0.05 and abs(centre) < 8:
                continue
            # Not the centre itself, where an antiderivative such as atan(tan(x/2)/3) may jump.
            found += [centre + share * width for share in (0.03, -0.7, 0.6, 1.7)]
    return found[:48]


__all__ = ["corners", "crowded", "divisions", "landmarks", "probes"]
