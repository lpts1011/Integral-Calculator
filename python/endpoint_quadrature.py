"""The value of an integral whose difficulty is at one end of a piece, at 25 digits.

Ordinary quadrature samples x itself. A peak of width 1e-6 beside 0, or x^(-0.99), falls
between its samples, and it reports a wrong number as converged. With x = c + L e^(-t) all
scales near c count the same, so such an integrand becomes a smooth function of t.

Where the integrand is a wave with an endless phase u, such as sin(1/x)/x, u itself becomes
the variable, and the areas between its zeros are summed with extrapolation.

Two different divisions of the interval must agree, or there is no answer.
"""

from __future__ import annotations

import math
import time
from functools import lru_cache

import own_precision

DIGITS = 25
SECONDS = 2.5
AGREES = 1e-10
# t = 64 e^s up to this s.
FARTHEST = 600


class _Late(Exception):
    pass


class _TooLarge(Exception):
    """exp of a huge number, which 1/(1 + exp(1/x)) meets near 0."""


@lru_cache(maxsize=64)
def number(expr, lower, upper, seconds: float = SECONDS):
    """(value, error) of the integral of ``expr`` from ``lower`` to ``upper`` (SymPy
    numbers, also infinite), or None."""
    mpmath = own_precision.context(DIGITS)
    from integral_analysis import analyze_points
    from parser_utils import as_fractions

    from solving import Float, oo

    if lower == upper:
        return 0.0, 0.0
    if expr.has(Float):
        expr = as_fractions(expr)
    expr = _exponentials(expr)
    sign = 1
    if bool(lower > upper):
        lower, upper, sign = upper, lower, -1
    end = time.monotonic() + seconds
    try:
        points = analyze_points(expr, lower, upper)
        if points is None:
            return None
        cuts = sorted(
            {lower, upper, *points},
            key=lambda p: math.inf * (1 if p == oo else -1) if p in (oo, -oo) else float(p),
        )
        values, sizes = [], []
        for share in ("0.5", "0.29"):
            pairs = zip(cuts, cuts[1:], strict=False)
            pieces = [_piece(expr, a, b, share, end) for a, b in pairs]
            values.append(sum(pieces))
            sizes.append(sum(abs(piece) for piece in pieces))
        gap, size = abs(values[0] - values[1]), max(sizes)
        # Nothing but zeros means that everything was missed.
        if not size or not mpmath.isfinite(size):
            return None
        # Large pieces of both signs can cancel to 0, but not to just any small number.
        nothing = mpmath.mpf("1e-18") * size
        if gap > max(AGREES * abs(values[0]), nothing):
            return None
        value = float(values[0])
        return (sign * value, float(gap)) if math.isfinite(value) else None
    except (_Late, ArithmeticError, ValueError, TypeError, AttributeError, NotImplementedError):
        return None


def _timed(function, end):
    def timed(value):
        if time.monotonic() > end:
            raise _Late
        return function(value)

    return timed


def _log_wave(local, h, phases, length, end):
    """sin(ln x) x^(-9/10): a plain damped wave in t = -ln h."""
    mpmath = own_precision.context(DIGITS)

    from solving import Dummy, log

    t = Dummy("t", positive=True)
    rates = {phase.subs(log(h), -t).diff(t) for phase in phases}
    if len(rates) != 1 or not next(iter(rates)).is_number:
        raise NotImplementedError
    rate = abs(mpmath.mpf(str(rates.pop().evalf(DIGITS + 10))))
    function = own_precision.function(h, local, DIGITS)
    start = -mpmath.log(mpmath.mpf(str(length.evalf(DIGITS + 10))))

    def damped(value):
        small = mpmath.exp(-value)
        return function(small) * small

    return mpmath.quadosc(_timed(damped, end), [start, mpmath.inf], omega=rate)


def _exponentials(expr):
    """2^(-1/x) as exp(-log(2)/x), so that one guard serves for all."""
    from parser_utils import x_sym

    from solving import exp, log

    return expr.replace(
        lambda part: (
            part.is_Pow
            and part.base.is_positive
            and part.exp.has(x_sym)
            and not part.base.has(x_sym)
        ),
        lambda part: exp(part.exp * log(part.base), evaluate=False),
    )


def _piece(expr, a, b, share, end):
    """From a to b, divided at a point inside and seen from both ends."""
    mpmath = own_precision.context(DIGITS)

    from solving import Rational, oo

    share = Rational(share)
    if a == -oo and b == oo:
        middle = Rational(1, 7) + share
    elif a == -oo:
        middle = b - 1 - share
    elif b == oo:
        middle = a + 1 + share
    else:
        middle = a + (b - a) * share
    total = mpmath.mpf(0)
    for point, side in ((a, 1), (b, -1)):
        length = abs(middle - point) if point not in (oo, -oo) else None
        waves = _wave_from_end(expr, point, side, length, middle, end)
        if waves is None:
            waves = _from_end(expr, point, side, length, middle, end)
        total += waves
    return total


def _wave_from_end(expr, point, side, length, middle, end):
    """The part up to the end of a wave with an endless phase; None when it is none."""
    mpmath = own_precision.context(DIGITS)
    from convergence import _endless_waves
    from integral_analysis import _near
    from parser_utils import x_sym

    from solving import Abs, Dummy, Mul, cos, log, oo, sin
    from solving.simplify.fu import TR8

    h, u = Dummy("h", positive=True), Dummy("u", positive=True)
    infinite = point in (oo, -oo)
    local = _near(expr, point, (1 if point == oo else -1) if infinite else side, h)
    phases = _endless_waves(local, h)
    if not phases:
        return None
    phase = phases[0]
    if point not in (oo, -oo) and phase.has(log):
        return _log_wave(local, h, phases, length, end)
    constant, moving = phase.as_independent(h, as_Add=True)
    factor, power = moving.as_independent(h, as_Add=False)
    base, exponent = power.as_base_exp()
    if base != h or not exponent.is_number or not exponent.is_negative or not factor.is_real:
        raise NotImplementedError
    size = Abs(factor)
    inverse = (u / size) ** (1 / exponent)
    ratios = [(other - constant).simplify() / moving for other in phases]
    if constant != 0 and len(phases) > 1 and any(ratio != 1 for ratio in ratios):
        raise NotImplementedError
    # |dh/du| du, with the phase written in u.
    changed = local.xreplace(
        {
            other: constant + (u if factor.is_positive else -u) * ratio.simplify()
            for other, ratio in zip(phases, ratios, strict=True)
        }
    )
    changed = changed.subs(h, inverse) * Abs(inverse.diff(u))
    if changed.has(h):
        raise NotImplementedError
    if infinite:
        start = size * (1 / Abs(middle)) ** exponent if middle != 0 else None
        if start is None or not (middle > 0) == (point == oo):
            raise NotImplementedError
    else:
        start = size * length**exponent
    total = mpmath.mpf(0)
    first = mpmath.mpf(str(start.evalf(DIGITS + 10)))
    for term in TR8(changed.expand()).expand().as_ordered_terms():
        waves = [f for f in Mul.make_args(term) if f.has(sin, cos)]
        if time.monotonic() > end:
            raise _Late
        if not waves:
            total += _from_end(term.subs(u, x_sym), oo, -1, None, start, end)
            continue
        if len(waves) != 1 or not isinstance(waves[0], (sin, cos)):
            raise NotImplementedError
        rate = Abs(waves[0].args[0].diff(u))
        if rate.has(u) or not rate.is_positive:
            raise NotImplementedError
        function = _timed(own_precision.function(u, term, DIGITS), end)
        total += mpmath.quadosc(
            function, [first, mpmath.inf], omega=mpmath.mpf(str(rate.evalf(DIGITS + 10)))
        )
    return total


# With so many digits a formula is tried when 25 do not agree with them.
DIGIT_STEPS = (DIGITS, 70, 150, 400)
CLOSEST = 8


def _digits_needed(function_of, places) -> int:
    """How many digits it takes to know the formula at some places. log(1 + exp(-100)) needs
    more than 60, and sin(x) - x + x^3/6 at 10^-4 more than 35."""
    for few, more in zip(DIGIT_STEPS, DIGIT_STEPS[1:], strict=False):
        mpmath = own_precision.context(more)
        rough, exact = function_of(few), function_of(more)
        good = True
        for place in places:
            try:
                first, second = (
                    rough(own_precision.context(few).mpf(place)),
                    exact(mpmath.mpf(place)),
                )
                good = abs(first - second) <= 1e-14 * abs(second)
            except Exception:
                continue
            if not good:
                break
        if good:
            return few
    return DIGIT_STEPS[-1]


def _evaluator(local, h, size):
    """The formula in the distance h from an end, with digits to spare for what cancels."""
    mpmath = own_precision.context(DIGITS)

    def function_of(digits):
        return own_precision.function(h, local, digits, _guards() if digits == DIGITS else None)

    needed = _digits_needed(function_of, [size * mpmath.mpf(s) for s in ("0.9", "0.37", "1e-2")])
    near = _digits_needed(function_of, [size * mpmath.mpf(10) ** -CLOSEST])
    if near > needed:
        return _with_the_power(local, h, size, near)
    if needed > DIGITS:
        exact, more = function_of(needed), own_precision.context(needed)

        def precise(place):
            return mpmath.mpmathify(exact(more.mpf(place)))

        return precise
    ordinary = function_of(DIGITS)
    closer = own_precision.function(h, local, 90)
    ninety = own_precision.context(90)

    def function(place):
        # 1 + h loses h itself below 1e-25.
        if place < 1e-10 and place > 1e-60:
            return mpmath.mpmathify(closer(ninety.mpf(place)))
        return ordinary(place)

    return function


def _far_evaluator(local, h):
    """The formula towards infinity: ln(1 + exp(-x)) needs 45 digits at 100."""
    mpmath = own_precision.context(DIGITS)

    def function_of(digits):
        return own_precision.function(h, local, digits, _guards() if digits == DIGITS else None)

    needed = _digits_needed(function_of, [mpmath.mpf(s) for s in ("0.1", "1", "7", "40")])
    if needed == DIGITS:
        return function_of(DIGITS)
    exact, more = function_of(needed), own_precision.context(needed)

    def precise(place):
        return mpmath.mpmathify(exact(more.mpf(place))) if place < 1e4 else mpmath.mpf(0)

    return precise


def _with_the_power(local, h, size, needed):
    """Where terms cancel ever more towards the end, as in (sin(x) - x + x^3/6)/x^5: many
    digits, and still closer to the end the power that the formula follows."""
    few, many = own_precision.context(DIGITS), own_precision.context(max(needed, 150))
    exact = own_precision.function(h, local, max(needed, 150))
    last = many.mpf(size) / 10**CLOSEST
    value, half = exact(last), exact(last / 2)
    if not value or not half or value / half <= 0:
        raise ValueError("not a power near the end")
    power = many.log(value / half, 2)
    if power < -0.5:
        raise ValueError("too large near the end")

    def function(place):
        place = many.mpf(place)
        found = value * (place / last) ** power if place < last else exact(place)
        return few.mpf(found.real) if many.im(found) == 0 else few.mpc(found)

    return function


def loses_digits(expr, lower, upper) -> bool:
    """Whether ordinary numbers cannot follow the formula near a finite limit or between."""

    from solving import Dummy, oo

    if lower == upper:
        return False
    h = Dummy("h", positive=True)
    way = 1 if bool(lower < upper) else -1
    size = 1.0 if oo in (abs(lower), abs(upper)) else abs(float(upper - lower))
    shares = ("0.9", "0.37", "1e-2", "1e-4")
    if oo in (abs(lower), abs(upper)):
        shares += ("7", "40")
    for end, side in ((lower, way), (upper, -way)):
        if end in (oo, -oo):
            continue
        local = _beside(expr, end + side * h)
        places = [own_precision.context(DIGITS).mpf(size) * float(share) for share in shares]
        if _digits_needed(lambda d, f=local: own_precision.function(h, f, d), places) > DIGITS:
            return True
    return False


def _beside(expr, place):
    """The formula at ``place``, with 10^9*(c + h) - 10^9*c worked out as 10^9*h."""
    from parser_utils import x_sym

    return expr.subs(x_sym, place).replace(
        lambda part: part.is_Add and part.count_ops() < 40, lambda part: part.expand()
    )


def _guards() -> dict:
    """For exp(-e^30), which is 0 at once. Its digits would take minutes."""
    mpmath = own_precision.context(DIGITS)

    def exp(value):
        real = mpmath.re(value)
        if real < -1e7:
            return mpmath.mpf(0)
        if real > 1e7:
            raise _TooLarge
        return mpmath.exp(value)

    def sinh(value):
        return (exp(value) - exp(-value)) / 2

    def cosh(value):
        return (exp(value) + exp(-value)) / 2

    def tanh(value):
        if abs(value) > 1e3:
            return mpmath.mpf(1 if value > 0 else -1)
        return mpmath.tanh(value)

    return {"exp": exp, "sinh": sinh, "cosh": cosh, "tanh": tanh}


def _from_end(expr, point, side, length, middle, end):
    mpmath = own_precision.context(DIGITS)
    from landmarks import landmarks

    from solving import Dummy, oo

    h = Dummy("h", positive=True)
    if point in (oo, -oo):
        # x = middle ± (e^t - 1): powers and logarithms far out are smooth in t.
        way = 1 if point == oo else -1
        local = _beside(expr, middle + way * h)
        function = _far_evaluator(local, h)

        def inner(t):
            grown = mpmath.expm1(t)
            return function(grown) * (grown + 1)
    else:
        local = _beside(expr, point + side * h)
        size = mpmath.mpf(str(length.evalf(DIGITS + 10)))
        function = _evaluator(local, h, size)

        def inner(t):
            h_value = size * mpmath.exp(-t)
            return function(h_value) * h_value if h_value else mpmath.mpf(0)

    def guarded(t):
        if time.monotonic() > end:
            raise _Late
        try:
            value = inner(t)
        except (ZeroDivisionError, OverflowError, _TooLarge):
            return mpmath.mpf(0)
        if mpmath.im(value):
            raise ValueError("not real")
        return value

    def late(s):
        t = 64 * mpmath.exp(s)
        return guarded(t) * t

    # The first scales one by one, where a peak can be, and around the width of a known one.
    marks = {0, 1, 2, 4, 8, 16, 32, 64}
    if point not in (oo, -oo):
        for centre, width in landmarks(expr):
            if abs(centre - float(point)) < width:
                edge = float(mpmath.log(size / width))
                marks.update(edge + k for k in (-1.6, -0.8, -0.3, 0, 0.3, 0.8, 1.6, 3))
    # Then t = 64 e^s, because the tail
    # of 1/(x ln(x)^(11/10)) is t^(-11/10).
    first = own_precision.quad(
        mpmath, guarded, sorted(t for t in marks if 0 <= t <= 64), maxdegree=6
    )
    total = first + own_precision.quad(mpmath, late, [0, 2, 8, 32, 128, FARTHEST], maxdegree=6)
    # 1/(x ln(x) ln(ln x)^2) is not done by then, and e^(-t) farther out has too many digits.
    if abs(late(mpmath.mpf(FARTHEST))) * FARTHEST > mpmath.mpf("1e-14") * abs(total):
        raise ValueError("the tail is too slow")
    return total
