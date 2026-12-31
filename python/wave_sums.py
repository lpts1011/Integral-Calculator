"""The number of an integral to infinity whose waves stand inside a formula, such as
ln(1 + sin(x)^2/x^2) or 1/(sqrt(x) + sin(x))^3.

No rule that follows one wave can take it, and ordinary quadrature stops in the middle of a
wave. Here the area is added over whole periods. What is left after the period that begins at
X is a series in falling powers of X, X^(1 - a) (c0 + c1 X^(-1) + c2 X^(-2) + ...), where a
is the power with which the integrand falls; with square roots the powers go by halves. A few partial sums determine the coefficients,
and with them the sum itself. Two sets of partial sums must agree, or there is no answer.
"""

from __future__ import annotations

import math
import time

import own_precision

DIGITS = 34
AGREES = 1e-11
SECONDS = 4.0


def number(expr, lower, upper, seconds: float = SECONDS):
    """(value, error) of the integral from a finite limit to infinity, or None."""
    from parser_utils import x_sym

    from solving import Integer, oo

    if not wanted(expr):
        return None
    if lower in (oo, -oo) and upper in (oo, -oo):
        halves = [number(expr, Integer(0), end, seconds / 2) for end in (upper, lower)]
        if lower == upper or None in halves:
            return None
        return halves[0][0] - halves[1][0], halves[0][1] + halves[1][1]
    if lower in (oo, -oo):
        found = number(expr, upper, lower, seconds)
        return None if found is None else (-found[0], found[1])
    if upper == -oo:
        found = number(expr.subs(x_sym, -x_sym), -lower, oo, seconds)
        return None if found is None else (-found[0], found[1])
    if upper != oo:
        return None
    try:
        return _sum(expr, lower, time.monotonic() + seconds)
    except (ArithmeticError, ValueError, TypeError, TimeoutError, NotImplementedError):
        return None


def wanted(expr) -> bool:
    """Whether a wave stands inside a power, a logarithm or a modulus."""
    from parser_utils import x_sym

    from solving import Abs, Pow, cos, exp, log, sin

    for part in expr.atoms(Pow, log, Abs, exp):
        inside = part.args[0]
        waves = [wave for wave in inside.atoms(sin, cos) if wave.has(x_sym)]
        if waves and not (isinstance(part, Pow) and part.exp.is_Integer and part.exp > 0):
            return True
    return False


def _period(expr):
    """(period, zeros of the waves inside |...| in one period) for linear phases."""
    from parser_utils import x_sym

    from solving import cos, pi, sin

    rates = []
    for wave in expr.atoms(sin, cos):
        rate = wave.args[0].diff(x_sym)
        if not rate.is_number or not rate.is_real or rate == 0:
            raise NotImplementedError
        rates.append(abs(rate))
    slowest = min(rates)
    ratios = [rate / slowest for rate in rates]
    if not all(ratio.is_Rational for ratio in ratios):
        raise NotImplementedError
    return 2 * pi / slowest * math.lcm(*(int(ratio.q) for ratio in ratios))


def _falling_power(expr):
    """a when the integrand falls like x^(-a) between its waves, from values very far out."""
    from parser_utils import x_sym

    mpmath = own_precision.context(4 * DIGITS)

    from solving import cos, sin

    for level in (0, 1, -1):
        still = expr.replace(lambda part: isinstance(part, (sin, cos)), lambda _w, v=level: v)  # noqa: B023
        function = own_precision.function(x_sym, still, 4 * DIGITS)
        try:
            sizes = [abs(function(mpmath.mpf(10) ** k)) for k in (24, 27)]
        except (ZeroDivisionError, ValueError):
            continue
        if all(sizes) and all(mpmath.isfinite(size) for size in sizes):
            return mpmath.log10(sizes[0] / sizes[1]) / 3
    raise NotImplementedError


def _kinks(expr, start, period, mpmath):
    """Where |sin(k*x + c)| has its corners in the first period."""
    from parser_utils import x_sym

    from solving import Abs, cos, sin

    found = []
    for part in expr.atoms(Abs):
        wave = part.args[0]
        if not isinstance(wave, (sin, cos)):
            raise NotImplementedError
        rate = mpmath.mpf(str(wave.args[0].diff(x_sym).evalf(DIGITS + 5)))
        phase = mpmath.mpf(str(wave.args[0].subs(x_sym, 0).evalf(DIGITS + 5)))
        shift = mpmath.pi / 2 if isinstance(wave, cos) else mpmath.mpf(0)
        first, last = sorted(
            (rate * start + phase - shift, rate * (start + period) + phase - shift)
        )
        k = math.ceil(first / mpmath.pi)
        while k * mpmath.pi < last:
            found.append((k * mpmath.pi + shift - phase) / rate - start)
            k += 1
    return sorted(place for place in found if 0 < place < period)


def _sum(expr, lower, end):
    from parser_utils import x_sym

    mpmath = own_precision.context(DIGITS)
    plain = own_precision.function(x_sym, expr, DIGITS)

    def function(x):
        if time.monotonic() > end:
            raise TimeoutError
        value = plain(x)
        if mpmath.im(value):
            raise ValueError("not real")
        return value

    power = mpmath.mpf(_falling_power(expr))
    step = _step(expr)
    if not power > 1:
        raise NotImplementedError
    start = mpmath.mpf(str(lower.evalf(DIGITS + 5)))
    period = mpmath.mpf(str(_period(expr).evalf(DIGITS + 5)))
    corners = _kinks(expr, start, period, mpmath)
    quarters = [period * k / 4 for k in range(5)]
    pieces = sorted({*quarters, *corners})
    sums, total = [], mpmath.mpf(0)
    for turn in range(_NODES[-1] + 1):
        begin = start + turn * period
        sums.append((begin, total))
        total += mpmath.quad(function, [begin + piece for piece in pieces], maxdegree=5)
    values = [
        _without_tail([sums[k] for k in nodes], power, step, mpmath) for nodes in (_FIRST, _SECOND)
    ]
    gap = abs(values[0] - values[1])
    if gap > AGREES * abs(values[0]):
        return None
    return float(values[0]), float(gap)


_FIRST = (5, 7, 9, 12, 15, 19, 24, 30, 37, 45, 54)
_SECOND = (6, 8, 11, 14, 18, 23, 29, 36, 44, 53, 60)
_NODES = tuple(sorted({*_FIRST, *_SECOND}))


def _step(expr) -> int:
    """2 when a square root of x makes the powers go by halves, else 1."""
    from solving import Pow

    halves = {part.exp.q for part in expr.atoms(Pow) if part.exp.is_Rational and part.exp.q <= 4}
    return max(halves, default=1)


def _without_tail(sums, power, step, mpmath):
    """S from S(X) = S - X^(1 - a)(c0 + c1 X^(-1/step) + ...) at as many X as unknowns."""
    rows, right = [], []
    for place, value in sums:
        powers = (1 - power - mpmath.mpf(k) / step for k in range(len(sums) - 1))
        rows.append([1, *(place**exponent for exponent in powers)])
        right.append(value)
    return mpmath.lu_solve(mpmath.matrix(rows), mpmath.matrix(right))[0]


__all__ = ["number", "wanted"]
