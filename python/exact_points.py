"""The exact coordinates of special points, such as (2√2, 8) for (2.828, 8).

The page finds the points as numbers. Here each number is worked out to 50 digits
and compared with forms such as p/q, √n, a·π, ln(a) and arcsin(a). A form counts only
when it solves the equations of its point exactly, so a chance likeness is never shown.
"""

from __future__ import annotations

import itertools
import time

import mpmath
from parser_utils import SAFE_LOCALS

from solving import (
    Abs,
    Derivative,
    E,
    Pow,
    Rational,
    S,
    Symbol,
    acos,
    asin,
    atan,
    diff,
    exp,
    expand,
    fraction,
    lambdify,
    log,
    pi,
    radsimp,
    root,
    sign,
    simplify,
    sqrt,
    sqrtdenest,
    together,
)
from solving.core import Mul
from solving.parsing.solving_parser import parse_expr

DIGITS = 50
CLOSE = mpmath.mpf("1e-32")
# How far the page's number may be from the true one.
ROOM = 1e-6
# A corner is found that much closer, and what is nearer is taken for it.
CORNER = 1e-9
# For a rough slope.
STEP = 1e-5
LONGEST = 24
# The points that are not reached in this time are asked for again.
SECONDS = 2.0
X, Y = Symbol("x", real=True), Symbol("y", real=True)
NAMES = {"log": "ln", "asin": "arcsin", "acos": "arccos", "atan": "arctan"}
KEPT_NAMES = {"sin", "cos", "tan", "sinh", "cosh", "tanh", "erf", "gamma"}
SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
ODD = (asin, atan)
ROOTS = {2: "√", 3: "∛", 4: "∜"}


# ---- writing a value ----


class _NoText(ValueError):
    """The value has a part that is not written on the graph."""


def _in_brackets(text: str) -> str:
    return f"({text})"


def _factor(expr) -> str:
    text = _text(expr)
    whole = not expr.is_Add and fraction(expr)[1] == 1 and not text.startswith("−")
    return text if whole else _in_brackets(text)


def _power(base, exponent) -> str:
    if exponent.is_Rational and exponent.q in ROOTS:
        inside = base**exponent.p
        text = _text(inside)
        plain = inside.is_Integer or inside in (pi, E) or isinstance(inside, log)
        return ROOTS[exponent.q] + (text if plain else _in_brackets(text))
    below = _factor(base)
    if base.is_Pow or (base.is_Function and exponent.is_Integer):
        below = _in_brackets(_text(base))
    if exponent.is_Integer and exponent > 0:
        return below + str(exponent).translate(SUPERSCRIPTS)
    above = _text(exponent)
    return f"{below}^{above}" if above.isalnum() else f"{below}^{_in_brackets(above)}"


def _product(expr) -> str:
    number, rest = expr.as_coeff_Mul()
    # π before the roots: 2π√3 cannot be misread.
    factors = sorted(Mul.make_args(rest), key=lambda item: item is not pi)
    parts = "·".join(_factor(item) for item in factors)
    if number == 1:
        return parts
    joint = "·" if parts[0].isdigit() else ""
    return f"{_text(number)}{joint}{parts}"


def _text(expr) -> str:
    if expr.is_Integer:
        return str(expr).replace("-", "−")
    if expr.could_extract_minus_sign() and not expr.is_Add:
        positive = -expr
        if type(positive) in ODD and positive.evalf(10) < 0:
            # Where the sign has moved out of a bracket that is negative itself.
            return _text_of_call(positive, -positive.args[0])
        return f"−{_text(positive) if not positive.is_Add else _factor(positive)}"
    above, below = fraction(together(expr) if expr.is_Add else expr)
    if below != 1:
        over = _text(above)
        under = _factor(below)
        if above.is_Add:
            over = _in_brackets(over)
        # 1/2π would be read as (1/2)·π.
        return f"{over}/{_in_brackets(under) if below.is_Mul else under}"
    if expr is pi:
        return "π"
    if expr is E:
        return "e"
    if expr.is_Add:
        text = ""
        # Positive terms first: 2 − √3.
        for term in sorted(expr.args, key=lambda item: item.could_extract_minus_sign()):
            if term.could_extract_minus_sign() and text:
                text += f" − {_text(-term)}"
            else:
                text += f" + {_text(term)}" if text else _text(term)
        return text
    if expr.is_Mul:
        return _product(expr)
    if isinstance(expr, exp):
        return _power(E, expr.args[0])
    if expr.is_Pow:
        return _power(expr.base, expr.exp)
    if expr.is_Function and len(expr.args) == 1:
        return _text_of_call(expr, expr.args[0])
    raise _NoText(str(expr))


def _text_of_call(call, argument) -> str:
    name = type(call).__name__
    if name not in NAMES and name not in KEPT_NAMES:
        raise _NoText(name)
    return f"{NAMES.get(name, name)}({_text(argument)})"


def _coordinate(value) -> list | None:
    """[text, number, whether it is a fraction] of the shortest way to write a value."""
    best = None
    for change in (lambda v: v, sqrtdenest, radsimp, expand, simplify):
        try:
            text = _text(change(value))
        except _NoText:
            continue
        if best is None or len(text) < len(best):
            best = text
        if value.is_Rational:
            break
    if best is None or len(best) > LONGEST:
        return None
    return [best, float(value.evalf(20)), bool(value.is_Rational)]


# ---- guessing a form ----


def _floor(value) -> int:
    return int(mpmath.floor(value))


def _fraction(value, most: int = 10_000):
    """The fraction that a number is, or None. In a number with very many digits before
    the point there is always one, which means nothing."""
    if abs(value) > 1_000_000:
        return None
    whole = int(mpmath.nint(value))
    if abs(value - whole) < CLOSE * (1 + abs(value)):
        return S(whole)
    # The continued fraction.
    (before, above), (under, below) = (1, _floor(value)), (0, 1)
    rest = value - above
    while abs(rest) > CLOSE:
        rest = 1 / rest
        term = _floor(rest)
        rest -= term
        before, above = above, term * above + before
        under, below = below, term * below + under
        if below > most:
            return None
        if abs(value - mpmath.mpf(above) / below) < CLOSE * (1 + abs(value)):
            return Rational(above, below)
    return None


def _relation(numbers, most: int):
    try:
        return mpmath.pslq(numbers, tol=CLOSE, maxcoeff=most, maxsteps=2000)
    except ValueError:
        return None


def _algebraic(value, most: int = 10_000):
    """Fractions, roots, and what solves a quadratic equation in x or x²."""
    if (found := _fraction(value, most)) is not None:
        yield found
        return
    side = 1 if value > 0 else -1
    for degree in (2, 3, 4, 5):
        if (found := _fraction(abs(value) ** degree, most)) is not None:
            yield side * root(found, degree)
            return
    for step in (1, 2):
        power = value**step
        if (found := _relation([1, power, power**2], most)) and found[2]:
            c, b, a = map(S, found)
            for branch in (1, -1):
                square = (-b + branch * sqrt(b**2 - 4 * a * c)) / (2 * a)
                if abs(mpmath.mpmathify(square.evalf(40)) - power) < CLOSE * (1 + abs(power)):
                    yield square if step == 1 else side * sqrtdenest(sqrt(square))
                    return


def _forms(value):
    """What the number might be, the plain forms first."""
    if abs(value) < CLOSE:
        yield S.Zero
        return
    yield from _algebraic(value)
    side = 1 if value > 0 else -1
    for form, number in ((pi, value / mpmath.pi), (1 / pi, value * mpmath.pi)):
        if (found := _fraction(number, 400)) is not None:
            yield found * form
    if (found := _fraction(value**2 / mpmath.pi, 400)) is not None:
        yield side * sqrt(found * pi)
    if (found := _relation([value, 1, mpmath.pi], 200)) and found[0]:
        yield -(found[1] + found[2] * pi) / S(found[0])
    # e^r, ln(a)/n and ln(a)/ln(b).
    if (found := _fraction(mpmath.log(abs(value)), 24)) is not None:
        yield side * exp(found)
    if abs(value) < 6:
        square = _fraction(mpmath.exp(value**2), 1000)
        if square is not None:
            yield side * sqrt(log(square))
    if abs(value) < 40:
        for times in (1, 2, 3, 4):
            for found in _algebraic(mpmath.exp(times * abs(value)), 1000):
                yield side * log(found) / times
        for base in (2, 3, 5, 6, 7, 10):
            if (found := _fraction(mpmath.mpf(base) ** value, 1000)) is not None:
                yield log(found) / log(base)
    # arcsin(1/3) before arcsin of a root.
    for plain, times in itertools.product((True, False), (S(1), S(2), S(3), S(4), S(1) / 2)):
        angle = value * times.p / times.q
        for turn, back in ((mpmath.sin, asin), (mpmath.cos, acos), (mpmath.tan, atan)):
            for found in _algebraic(turn(angle), 200):
                if found.is_Rational is not plain:
                    continue
                first = back(found)
                near = mpmath.mpmathify(first.evalf(40))
                sides = [(first, near)]
                if back is asin:
                    sides.append((pi - first, mpmath.pi - near))
                if back is acos:
                    sides.append((-first, -near))
                for form, number in sides:
                    turns = _fraction((angle - number) / mpmath.pi, 1)
                    if turns is not None:
                        yield (form + turns * pi) / times


# ---- proving it ----


def _without_empty_roots(expr):
    """With 0 for each root of something that is 0 without looking like it. Digits get
    lost under such a root, and it cannot be written shortly."""
    return expr.replace(
        lambda part: part.is_Pow and part.exp.is_Rational and part.exp.q > 1 and part.exp > 0,
        lambda part: S.Zero if _is_zero(part.base) else part,
    )


def _is_zero(expr) -> bool:
    """Whether the expression, which has no letters, is exactly 0."""
    if expr == 0:
        return True
    if expr.free_symbols or expr.has(S.NaN, S.ComplexInfinity, S.Infinity, S.NegativeInfinity):
        return False
    expr = _without_empty_roots(expr)
    if expr == 0:
        return True
    size = expr.evalf(25, maxn=60)
    if not size.is_number or abs(size) > 1e-18:
        return False
    return expand(expr) == 0 or simplify(expr) == 0 or expr.equals(0) is True


def _numbers(expressions, letters, start):
    """The solution near the start to 50 digits, or None."""
    function = lambdify(letters, expressions, "mpmath")
    try:
        found = mpmath.findroot(function, start, tol=mpmath.mpf(10) ** (-2 * DIGITS + 12))
    except (ValueError, ArithmeticError, TypeError, NameError):
        return None
    found = list(found) if len(letters) > 1 else [found]
    for value, near in zip(found, start, strict=False):
        if mpmath.im(value) or abs(value - near) > ROOM * (1 + abs(near)):
            return None
    return [mpmath.re(value) for value in found]


def _inside(equation, start: float) -> list:
    """What is 0 near ``start`` inside the equation: u of √u, |u| and u³, and u ∓ 1 of
    arcsin(u) and arccos(u), and the factors of products. There the curve has an end, a corner or is level, so that
    the equation itself does not lead to its solution. √tan(x) at π is such a point."""
    parts = [power.base for power in equation.atoms(Pow) if power.exp.is_Rational]
    parts += [call.args[0] for call in equation.atoms(Abs)]
    # In a product more than one factor can be 0 there.
    parts += [factor for product in equation.atoms(Mul) for factor in product.args]
    parts += [call.args[0] - side for call in equation.atoms(asin, acos) for side in (1, -1)]
    near = []
    for part in dict.fromkeys(parts):
        # |u| is no better than u, and the slopes of such parts are endless.
        if part == X or not part.has(X) or part.has(Abs, sign, Derivative):
            continue
        try:
            here, beside = (complex(part.subs(X, at).evalf(20)) for at in (start, start + STEP))
        except (TypeError, ValueError):
            continue
        size, steep = abs(here), abs(beside - here) / STEP
        if size <= 10 * ROOM * (1 + abs(start)) * (1 + steep):
            near.append(part)
            # 1 − sin(x) is level itself where it is 0.
            if steep < 1e-3:
                near.append(diff(part, X))
    # The plainest first; more are not worth the time.
    return sorted(near, key=lambda part: part.count_ops())[:3]


def _solved(equation, start: float, shown=None):
    """The exact x near ``start`` that solves the equation, or None.

    ``shown`` is what must be 0 there, when that is not the equation itself."""
    shown = equation if shown is None else shown
    if not equation.has(X) or equation.has(Derivative):
        return None
    # A plain number needs no more digits, and there may be a corner or an end.
    plain = Rational(start).limit_denominator(1000)
    if abs(float(plain) - start) < 1e-9 * (1 + abs(start)) and _is_zero(shown.subs(X, plain)):
        return plain
    for part in [equation, *_inside(equation, start)]:
        found = _numbers(part, [X], (start, start + 1e-7 * (1 + abs(start))))
        for form in itertools.islice(_forms(found[0]), 6) if found else ():
            if _is_zero(shown.subs(X, form)):
                return form
    return None


def _solved_pair(equations, start, shown):
    """The same for x and y in two equations."""
    found = _numbers(equations, [X, Y], tuple(start))
    if not found:
        return None
    across, up = (list(itertools.islice(_forms(value), 3)) for value in found)
    for x, y in itertools.product(across, up):
        if all(_is_zero(part.subs({X: x, Y: y})) for part in shown):
            return x, y
    return None


def _real_roots(expr, x: float, y: float):
    """The same near (x, y) with the odd roots of negative numbers real, as the graph
    draws them: ∛u is −∛(−u) where u is negative."""

    def change(base, exponent):
        try:
            size = complex(base.subs({X: x, Y: y}).evalf(20))
        except (TypeError, ValueError):
            return Pow(base, exponent)
        if abs(size.imag) > 1e-12 or size.real >= -ROOM:
            return Pow(base, exponent)
        return S.NegativeOne**exponent.p * Pow(-base, exponent)

    return expr.replace(
        lambda part: (
            part.is_Pow
            and part.exp.is_Rational
            and part.exp.q % 2 == 1
            and part.exp.q > 1
            and bool(part.free_symbols)
        ),
        lambda part: change(part.base, part.exp),
    )


class _Curve:
    """y = f(x), or left = right."""

    def __init__(self, parts: list[str]):
        names = {**SAFE_LOCALS, "x": X, "y": Y}
        read = [parse_expr(part.replace("^", "**"), local_dict=names) for part in parts]
        self.height = read[0] if len(read) == 1 else None
        self.apart = Y - read[0] if len(read) == 1 else read[0] - read[1]
        if self.apart.free_symbols - {X, Y}:
            raise ValueError("a letter without a value")

    def near(self, x: float, y: float) -> _Curve:
        """The curve as it is near a point."""
        same = object.__new__(_Curve)
        same.height = None if self.height is None else _real_roots(self.height, x, y)
        same.apart = _real_roots(self.apart, x, y)
        return same


def _own_and_met(curve: _Curve, others: list[_Curve], x: float, y: float):
    """The exact point near (x, y), from the first condition that gives one."""
    height = curve.height
    if height is not None:
        slope = diff(height, X)
        conditions = [(height, None), (slope, None)]
        for other in others:
            apart = other.apart.subs(Y, height)
            conditions += [(apart, None), (diff(apart, X), apart)]
        for equation, shown in conditions:
            found = _solved(equation, x, shown)
            if found is not None:
                yield found, height.subs(X, found)
        # A corner that is higher or lower than what is beside it, as in |x| − |x − 1|.
        for part in _inside(height, x):
            found = _solved(part, x)
            if found is not None and abs(float(found.evalf(20)) - x) < CORNER * (1 + abs(x)):
                yield found, height.subs(X, found)
        return
    if abs(y) < ROOM and (found := _solved(curve.apart.subs(Y, 0), x)) is not None:
        yield found, S.Zero
    level = [curve.apart, diff(curve.apart, X)]
    pairs = [(level, level)]
    for other in others:
        if other.height is not None:
            apart = curve.apart.subs(Y, other.height)
            for equation, shown in ((apart, None), (diff(apart, X), apart)):
                if (found := _solved(equation, x, shown)) is not None:
                    yield found, other.height.subs(X, found)
            continue
        both = [curve.apart, other.apart]
        turning = diff(both[0], X) * diff(both[1], Y) - diff(both[0], Y) * diff(both[1], X)
        pairs += [(both, both), ([curve.apart, turning], both)]
    for equations, shown in pairs:
        if (found := _solved_pair(equations, (x, y), shown)) is not None:
            yield found


def _point(curve, others, x: float, y: float):
    curve, others = curve.near(x, y), [other.near(x, y) for other in others]
    for across, up in _own_and_met(curve, others, x, y):
        up = S.Zero if abs(y) < ROOM and _is_zero(up) else _without_empty_roots(up)
        if abs(float(up.evalf(20)) - y) > 1e3 * ROOM * (1 + abs(y)):
            continue
        written = [_coordinate(across), _coordinate(up)]
        if all(written):
            return written
    return None


def exact_points(curve: list[str], others: list[list[str]], points: list[list[float]]) -> list:
    """For each point [x, y] of the curve its two coordinates, each as [text, number,
    whether it is a fraction]; None where no exact form was found; and "later" where the
    time was up. A curve is [f(x)] or the two sides of an equation."""
    end = time.monotonic() + SECONDS
    marked = _Curve(curve)
    known = []
    for other in others:
        try:
            known.append(_Curve(other))
        except Exception:  # another line, which cannot be read here
            continue
    found = []
    with mpmath.workdps(DIGITS):
        for x, y in points:
            if time.monotonic() > end and found:
                found.append("later")
                continue
            try:
                found.append(_point(marked, known, x, y))
            except Exception:  # the number stays, which is always right
                found.append(None)
    return found
