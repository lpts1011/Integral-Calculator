"""Definite integrals by theorems the engines do not try.

Whole periods, the halves of a symmetric interval, x -> a + b - x and
x -> ab/x, sums over the steps of floor, the substitution theorems for the
whole line, and residues. Each rule either applies exactly or returns None.
The caller still compares the value with a numerical one when there is one.
"""

from __future__ import annotations

import contextlib
import math
import time
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise

SECONDS = 3.0
# Steps of floor that are added one by one; more only by a formula.
MAX_STEPS = 6000


def _x():
    from parser_utils import x_sym

    return x_sym


class _Search:
    """One question: the interval rules may ask for simpler integrals, up to a depth and a time."""

    def __init__(self, seconds=SECONDS):
        self.deadline = time.monotonic() + seconds
        # A value found by adding pieces, when its exact form is too long to show.
        self.number = None
        # The first rule that applied, which describes the method.
        self.rule = None

    def value(self, expr, a, b, depth=0, ask_sympy=True):
        """The exact integral of ``expr`` from a to b by a rule or by SymPy, or None."""
        from solving import Integer

        if expr == 0 or a == b:
            return Integer(0)
        if not expr.has(_x()):
            return expr * (b - a) if (b - a).is_finite else None
        if depth > 3 or time.monotonic() > self.deadline:
            return None
        from antiderivative_rules import needs_rules_first

        rules = RULES
        if needs_rules_first(expr):
            # Nothing may expand (1 - x^2025)^2025.
            rules = (_odd, _beta, _full_turn, _whole_periods, _antiderivative, *RULES)
        for rule in rules:
            with contextlib.suppress(Exception):
                found = rule(self, expr, a, b, depth)
                if found is not None and _is_value(found):
                    if not depth:
                        self.rule = rule.__name__
                    return found
            if time.monotonic() > self.deadline:
                return None
        return self.plain(expr, a, b) if depth and ask_sympy else None

    def plain(self, expr, a, b):
        """SymPy's value, checked against a number, for a part of a larger question."""
        from symbolic_methods import safe_integrate

        from solving import Integral

        found, by_limits = None, False
        with contextlib.suppress(Exception):
            found = safe_integrate(expr, (_x(), a, b))
        if found is None or found.has(Integral):
            with contextlib.suppress(Exception):
                found, by_limits = _between_limits(expr, a, b), True
        if found is None or found.has(Integral) or not _is_value(found):
            return None
        verdict = agrees(found, expr, a, b)
        # The antiderivative may jump between the limits, so they need a number that agrees.
        return found if verdict or (verdict is None and not by_limits) else None


def _between_limits(expr, a, b):
    """F(b) - F(a) with one-sided limits, for a primitive found only without limits."""
    from symbolic_methods import safe_integrate

    from solving import Integral, expand_trig, limit

    x = _x()
    for shape in (expr, expand_trig(expr)):
        primitive = safe_integrate(shape, x)
        if not primitive.has(Integral):
            return limit(primitive, x, b, "-") - limit(primitive, x, a, "+")
    return None


def _is_value(found):
    from solving import AccumBounds, Integral, nan, oo, zoo

    return not found.free_symbols and not found.has(nan, oo, -oo, zoo, Integral, AccumBounds)


@lru_cache(maxsize=64)
def _quadrature(expr, a, b):
    """A rule and the final check ask for the same number."""
    from symbolic_methods import tanh_sinh

    return tanh_sinh(expr, a, b)


def agrees(form, expr, a, b):
    """True or False against tanh-sinh quadrature; None when that does not converge."""
    number = _quadrature(expr, float(a), float(b))
    if number is None:
        return None
    try:
        value = complex(form.evalf(25))
    except Exception:
        return False
    if abs(value - number[0]) > 1e-8 * max(1e-3, abs(number[0])):
        return False
    from symbolic_methods import corrected_small_part

    return corrected_small_part(expr, a, b, form) is None


def exact_value(expr, a, b, seconds=SECONDS):
    """The exact integral of ``expr`` over [a, b] by one of the rules, or None."""
    return search(expr, a, b, seconds)[0]


def search(expr, a, b, seconds=SECONDS):
    """(exact form or None, number or None, rule) of the integral of ``expr`` over [a, b]."""
    if a == b or not (a.is_extended_real and b.is_extended_real):
        return None, None, None
    question = _Search(seconds)
    swap = bool(a > b)
    found = question.value(expr, *((b, a) if swap else (a, b)))
    number = question.number
    if swap:
        found, number = (None if v is None else -v for v in (found, number))
    return found, number, question.rule or ("_steps" if number is not None else None)


# Whole periods.


def _odd(search, expr, a, b, depth):
    """0 for an odd integrand without poles, before anything expands sin(x)^2025."""
    from solving import Function, Integer, Pow, cos, cosh, exp, sin, sinh

    x = _x()
    if a != -b or not b.is_finite:
        return None
    calm = all(isinstance(part, (sin, cos, exp, sinh, cosh)) for part in expr.atoms(Function))
    calm = calm and all(p.exp.is_nonnegative or not p.base.has(x) for p in expr.atoms(Pow))
    if not calm or expr.subs(x, -x, simultaneous=True) != -expr:
        return None
    return Integer(0)


def _whole_periods(search, expr, a, b, depth):
    """|sin(2018x)| on [0, 2018*pi] is 2018^2 times one arch."""
    from integral_analysis import common_period

    from solving import Integer

    if not (b - a).is_finite:
        return None
    period = common_period(expr)
    if period is None:
        return None
    count = (b - a) / period
    if not count.is_Integer or count < 2:
        return None
    one = search.value(expr, Integer(0), period, depth + 1)
    return None if one is None else count * one


def _shrinking_waves(search, expr, a, b, depth):
    """f(x + P) = q*f(x) with |q| < 1, as exp(-2x)|sin(x)|: one period over 1 - q."""
    from integral_analysis import common_period

    from solving import Mul, cancel, exp, oo, powsimp, simplify

    x = _x()
    if b is not oo or not a.is_finite or not isinstance(expr, Mul):
        return None
    fading = [
        part
        for part in expr.args
        if part.has(x) and simplify(part.diff(x) / part).is_number and part.is_positive is not False
    ]
    waves = expr / Mul(*fading)
    if not fading or not waves.has(x):
        return None
    period = common_period(waves)
    if period is None:
        return None
    factor = Mul(*fading)
    q = simplify(powsimp(cancel(factor.subs(x, x + period) / factor)))
    if q.has(x) or not 0 < float(q) < 1:
        return None
    one = search.value(expr, a, a + period, depth + 1)
    return None if one is None else simplify((one / (1 - q)).rewrite(exp))


def _frullani(search, expr, a, b, depth):
    """(f(px) - f(qx))/x on [0, oo) is (f(0) - f(oo))*log(q/p); also more terms whose
    coefficients add up to 0."""
    from solving import Add, expand_mul, log, oo

    x = _x()
    if a != 0 or b is not oo:
        return None
    terms = [term.as_independent(x) for term in Add.make_args(expand_mul(expand_mul(expr) * x))]
    if not 2 <= len(terms) <= 6 or not all(part.has(x) for _c, part in terms):
        return None
    c0, shape = terms[0]
    weights, logs = c0, 0
    for c, part in terms[1:]:
        found = _same_shape(shape, part)
        if found is None:
            return None
        scale, ratio = found
        weights += c * ratio
        logs += c * ratio * log(scale)
    if weights.equals(0) is not True:
        return None
    ends = _calm_limits(shape)
    return None if ends is None else -(ends[0] - ends[1]) * logs


def _same_shape(shape, other):
    """(k, r) with other(x) = r*shape(k*x) and k > 0, or None."""
    from solving import simplify

    x = _x()
    for power, c in _rates(shape):
        for other_power, d in _rates(other):
            if power != other_power:
                continue
            scale = (d / c) ** (1 / power)
            ratio = simplify(other / shape.subs(x, scale * x))
            if ratio.is_number:
                return scale, ratio
    return None


def _rates(expr):
    """(n, |c|) for every c*x^n with n > 0 in the formula."""
    from solving import Function, Mul, Pow

    x = _x()
    parts = expr.atoms(Mul, Pow) | {part for call in expr.atoms(Function) for part in call.args}
    found = set()
    for part in parts:
        c, rest = part.as_independent(x)
        base, power = rest.as_base_exp()
        if base == x and power.is_Rational and power > 0 and c != 0:
            found.add((power, abs(c)))
    return found


def _calm_limits(shape):
    """The finite limits of f at 0 and at oo, for an f that is finite in between; or None."""
    from solving import limit, oo

    x = _x()
    ends = [limit(shape, x, 0, "+"), limit(shape, x, oo)]
    if not all(_is_value(end) and end.is_finite for end in ends):
        return None
    return ends


def _root_of_square(search, expr, a, b, depth):
    """sqrt(1 + cos(2x)) is sqrt(2)*|cos(x)|, which ``_pieces`` cuts at its zeros."""
    from antiderivative_rules import _half_angles, square_root

    from solving import Abs, Pow

    known = {}
    for root in expr.atoms(Pow):
        total = root.base
        if not (root.exp.is_Rational and root.exp.q == 2 and root.exp > 0):
            continue
        if total.is_Add and total.has(_x()) and total.count_ops() < 25:
            inside = square_root(_half_angles(total))
            if inside is not None:
                known[root] = Abs(inside) ** (2 * root.exp)
    return search.value(expr.xreplace(known), a, b, depth + 1) if known else None


def _sums_to_products(search, expr, a, b, depth):
    """(sin(20x) + sin(19x))/(cos(20x) + cos(19x)) is tan(39x/2)."""
    from antiderivative_rules import _has_wave

    from solving.simplify.fu import TR9

    top, bottom = expr.as_numer_denom()
    if not (top.is_Add and bottom.is_Add and _has_wave(top) and _has_wave(bottom)):
        return None
    short = TR9(top) / TR9(bottom)
    if short.count_ops() > 0.7 * expr.count_ops():
        return None
    return search.value(short, a, b, depth + 1)


def _pieces(search, expr, a, b, depth):
    """|u|, sign, max and min: the interval is cut where they change."""
    from numeric_methods import find_symbolic_singularities

    from solving import Abs, Max, Min, sign

    parts = expr.atoms(Abs, sign, Max, Min)
    parts = [part for part in parts if part.has(_x())]
    if not parts or not (b - a).is_finite:
        return None
    lo, hi = float(a), float(b)
    cuts = {}
    for part in parts:
        if isinstance(part, (Abs, sign)):
            differences = [part.args[0]]
        else:
            first = part.args
            differences = [p - q for i, p in enumerate(first) for q in first[i + 1 :]]
        for difference in differences:
            for point in find_symbolic_singularities(1 / difference, lo, hi, symbolic=True):
                if lo < float(point) < hi:
                    cuts.setdefault(round(float(point), 12), point)
    if not cuts or len(cuts) > 40:
        return None
    total = 0
    for left, right in pairwise([a, *(cuts[key] for key in sorted(cuts)), b]):
        plain = _without_kinks(expr, (left + right) / 2)
        if plain is None:
            return None
        part = search.value(plain, left, right, depth + 1)
        if part is None:
            return None
        total += part
    return total


def _without_kinks(expr, middle):
    """The formula with |u|, sign, max and min replaced by what they equal near ``middle``."""
    from solving import Abs, Integer, Max, Min, sign

    x = _x()
    for _ in range(6):
        inner = [
            part
            for part in expr.atoms(Abs, sign, Max, Min)
            if not any(arg.has(Abs, sign, Max, Min) for arg in part.args)
        ]
        if not inner:
            return expr
        chosen = {}
        for part in inner:
            values = [arg.subs(x, middle).evalf(30) for arg in part.args]
            if not all(value.is_real for value in values):
                return None
            if isinstance(part, Abs):
                chosen[part] = part.args[0] if values[0] > 0 else -part.args[0]
            elif isinstance(part, sign):
                chosen[part] = Integer(1) if values[0] > 0 else Integer(-1)
            else:
                pick = max if isinstance(part, Max) else min
                chosen[part] = part.args[values.index(pick(values))]
        expr = expr.xreplace(chosen)
    return None


# Quotients of trigonometric polynomials over a full turn.


def _full_turn(search, expr, a, b, depth):
    """The constant term of a quotient of trigonometric polynomials that divides exactly."""
    from solving import Rational, pi

    x = _x()
    turns = (b - a) / (2 * pi)
    if not turns.is_Rational or (2 * turns).is_Integer is False or not expr.has(x):
        return None
    found = _laurent(expr)
    if found is None:
        return None
    top, bottom = found
    quotient = _divide(top, bottom)
    if quotient is None:
        return None
    if not turns.is_Integer:
        # Half a turn: every wave has a whole period there, or the terms are cosines from 0.
        even = all(power % 2 == 0 for power in quotient)
        cosines = a % pi == 0 and all(quotient.get(-p) == c for p, c in quotient.items())
        if not even and not cosines:
            return None
    real, imaginary = quotient.get(0, (Fraction(0), Fraction(0)))
    if imaginary:
        return None
    return Rational(real.numerator, real.denominator) * (b - a)


def _laurent(expr):
    """(numerator, denominator) as {power of e^(ix): (real, imaginary)}, or None."""
    from solving import cos, cot, csc, pi, sec, sin, tan

    x = _x()
    half = Fraction(1, 2)
    one = {0: (Fraction(1), Fraction(0))}

    def times(p, q):
        if len(p) * len(q) > 4_000_000:
            raise OverflowError
        out = {}
        for i, (a, b) in p.items():
            for j, (c, d) in q.items():
                e, f = out.get(i + j, (0, 0))
                out[i + j] = (e + a * c - b * d, f + a * d + b * c)
        return {k: v for k, v in out.items() if v != (0, 0)}

    def plus(p, q):
        out = dict(p)
        for k, (c, d) in q.items():
            a, b = out.get(k, (0, 0))
            out[k] = (a + c, b + d)
        return {k: v for k, v in out.items() if v != (0, 0)}

    def power(p, n):
        if len(p) == 2:
            (i, u), (j, v) = p.items()
            out, coefficient = {}, 1
            us, vs = [one[0]], [one[0]]
            for _ in range(n):
                us.append(_times(us[-1], u))
                vs.append(_times(vs[-1], v))
            for k in range(n + 1):
                c, d = _times(us[n - k], vs[k])
                out[i * (n - k) + j * k] = (c * coefficient, d * coefficient)
                coefficient = coefficient * (n - k) // (k + 1)
            return out
        out = one
        while n:
            if n & 1:
                out = times(out, p)
            n >>= 1
            if n:
                p = times(p, p)
        return out

    def read(part):
        if part.is_Rational:
            return {0: (Fraction(int(part.p), int(part.q)), Fraction(0))} if part else {}, one
        if part.is_Add:
            top, bottom = read(part.args[0])
            for item in part.args[1:]:
                p, q = read(item)
                if q == bottom:
                    top = plus(top, p)
                else:
                    top, bottom = plus(times(top, q), times(p, bottom)), times(bottom, q)
            return top, bottom
        if part.is_Mul:
            top, bottom = one, one
            for item in part.args:
                p, q = read(item)
                top, bottom = times(top, p), times(bottom, q)
            return top, bottom
        if part.is_Pow and part.exp.is_Integer:
            p, q = read(part.base)
            n = int(part.exp)
            return (power(p, n), power(q, n)) if n > 0 else (power(q, -n), power(p, -n))
        if isinstance(part, (sin, cos, tan, cot, sec, csc)):
            rate, shift = part.args[0].diff(x), part.args[0].subs(x, 0)
            quarter = 2 * shift / pi
            if not rate.is_Integer or not quarter.is_Integer:
                raise ValueError
            k, turn = int(rate), [(1, 0), (0, 1), (-1, 0), (0, -1)][int(quarter) % 4]
            c, d = (half * turn[0], half * turn[1])
            cosine = plus({k: (c, d)}, {-k: (c, -d)})
            sine = plus({k: (d, -c)}, {-k: (d, c)})
            kinds = {
                sin: (sine, one),
                cos: (cosine, one),
                tan: (sine, cosine),
                cot: (cosine, sine),
                sec: (one, cosine),
                csc: (one, sine),
            }
            return kinds[type(part)]
        raise ValueError

    try:
        return read(expr)
    except (ValueError, OverflowError, KeyError):
        return None


def _times(p, q):
    return p[0] * q[0] - p[1] * q[1], p[0] * q[1] + p[1] * q[0]


def _divide(top, bottom):
    """The exact quotient of two Laurent polynomials, or None when one does not divide."""
    if not bottom:
        return None
    lead = max(bottom)
    c, d = bottom[lead]
    size = c * c + d * d
    inverse = (c / size, -d / size)
    rest, out = dict(top), {}
    floor = min(top, default=0) - min(bottom)
    others = [(k - lead, v) for k, v in bottom.items() if k != lead]
    heads = sorted(rest)
    import heapq

    heap = [-k for k in heads]
    heapq.heapify(heap)
    while heap:
        k = -heapq.heappop(heap)
        value = rest.pop(k, None)
        if value is None or value == (0, 0):
            continue
        if k - lead < floor or len(out) > 200_000:
            return None
        factor = _times(value, inverse)
        out[k - lead] = factor
        for shift, coefficient in others:
            a, b = _times(factor, coefficient)
            place = k + shift
            if place in rest:
                e, f = rest[place]
                rest[place] = (e - a, f - b)
            else:
                rest[place] = (-a, -b)
                heapq.heappush(heap, -place)
    return out


# Symmetries of the interval.


def _hides_big_powers(expr) -> bool:
    """exp(-10^8*(log(x) - 1)^2) holds the factor x^(2*10^8), which cancel would expand."""
    from solving import Integer, exp, log

    return any(
        part.has(log) and any(abs(number) > 1000 for number in part.atoms(Integer))
        for part in expr.atoms(exp)
    )


def _simpler(expr):
    """Cancel what a reflection produces, with roots and huge powers as plain letters."""
    from solving import Dummy, Pow, cancel, cot, factor_terms, floor, tan

    x = _x()
    expr = _floor_pairs(expr)
    if not expr.has(x) or _hides_big_powers(expr):
        return expr
    letters = {}

    def letter(part):
        base, power = part.as_base_exp()
        if isinstance(base, cot):
            base, power = tan(base.args[0]), -power
        name = letters.setdefault((base, abs(power)), Dummy(positive=True))
        return name if power.is_positive else 1 / name

    plain = expr.replace(
        lambda part: (
            isinstance(part, Pow)
            and part.has(x)
            and (not part.exp.is_Integer or abs(part.exp) > 12)
            and part.exp.is_number
        ),
        letter,
    )
    back = {name: Pow(base, power) for (base, power), name in letters.items()}
    if plain.count_ops() > 150:
        return expr
    reduced = cancel(plain) if not plain.has(floor) else plain
    return factor_terms(reduced.xreplace(back))


def _floor_pairs(expr):
    """floor(u) + floor(-u) is -1 except at single points."""
    from solving import Add, floor

    def pairs(total):
        terms = list(total.args)
        coefficients = {}
        for term in terms:
            c, part = term.as_coeff_Mul()
            if isinstance(part, floor):
                coefficients[part.args[0]] = c
        change = 0
        for u, c in list(coefficients.items()):
            if coefficients.get(-u) == c and u in coefficients:
                change += -c - c * floor(u) - c * floor(-u)
                del coefficients[u], coefficients[-u]
        return Add(*terms, change) if change else total

    return expr.replace(lambda part: isinstance(part, Add) and part.has(floor), pairs)


def _reflection(search, expr, a, b, depth):
    """Half of the integral of f(x) + f(a + b - x), when that is simpler."""
    if not (b - a).is_finite:
        return None
    x = _x()
    return _folded(search, expr, expr.subs(x, a + b - x, simultaneous=True), a, b, depth)


def _folded(search, expr, other, a, b, depth):
    from solving import expand_trig

    total = expr + other
    best = None
    for candidate in (_simpler(total), _simpler(expand_trig(total)) if depth == 0 else None):
        if candidate is None:
            continue
        if not candidate.has(_x()):
            return candidate * (b - a) / 2 if (b - a).is_finite else None
        if best is None or candidate.count_ops() < best.count_ops():
            best = candidate
    if best.count_ops() >= 0.9 * expr.count_ops():
        return None
    whole = search.value(best, a, b, depth + 1)
    return None if whole is None else whole / 2


def _inversion(search, expr, a, b, depth):
    """x -> c/x, which maps [1/c', c'] and (0, oo) to themselves."""
    from solving import oo

    x = _x()
    if a == 0 and b is oo:
        product = a + 1
    elif a.is_positive and b.is_finite and a * b == 1:
        product = a * b
    else:
        return None
    from solving import expand_log, expand_power_base, powdenest

    swapped = expr.subs(x, product / x, simultaneous=True)
    swapped = expand_log(powdenest(swapped, force=True), force=True)
    return _folded(
        search, expr, expand_power_base(swapped, force=True) * product / x**2, a, b, depth
    )


def _for_positive(expr):
    """The formula on x > 0, where |x| is x."""
    from solving import Abs, sign

    x = _x()
    return expr.subs({Abs(x): x, Abs(1 / x): 1 / x, sign(x): 1})


def _even_part(search, expr, a, b, depth):
    """On [-a, a] only the even part counts: twice its integral over [0, a]."""
    from solving import Integer, expand_trig, simplify

    x = _x()
    mirrored = expr.subs(x, -x, simultaneous=True)
    if a != -b or (depth and mirrored != expr):
        return None
    even = (expr + mirrored) / 2
    if mirrored == expr:
        # Half the interval is no easier for SymPy unless |x| has gone.
        plain = _for_positive(expr)
        half = search.value(plain, Integer(0), b, depth + 1, ask_sympy=plain != expr)
        return None if half is None else 2 * half
    reduced = expand_trig(simplify(even)) if even.count_ops() < 60 else even
    if reduced.count_ops() > 1.5 * expr.count_ops() + 4:
        return None
    half = search.value(_for_positive(reduced), Integer(0), b, depth + 1)
    return None if half is None else 2 * half


# floor and ceil.


def _floors_only(expr):
    """ceil(u) as floor(u) + 1, true except where u is an integer.

    ceil(2025/floor(x)) keeps its ceil: its argument stays constant between steps.
    """
    from solving import Add, ceiling, floor

    steps = (floor, ceiling)

    def whole_terms_out(part):
        """floor(x - floor(x)) is floor(x) - floor(x)."""
        whole = [
            term
            for term in Add.make_args(part.args[0])
            if term.is_integer
            or (term.as_coeff_Mul()[0].is_Integer and term.as_coeff_Mul()[1].func in steps)
        ]
        return floor(part.args[0] - Add(*whole)) + Add(*whole)

    for _ in range(4):
        expr = expr.replace(lambda part: isinstance(part, floor), whole_terms_out)
        found = [part for part in expr.atoms(ceiling) if _moves(part.args[0])]
        if not found:
            return expr
        expr = expr.xreplace(
            {
                part: part.args[0] if part.args[0].is_integer else floor(part.args[0]) + 1
                for part in found
                if not part.args[0].has(ceiling)
            }
        )
    return expr


def _moves(u):
    """Whether u changes between the steps, so x appears outside floor and ceil."""
    from solving import Dummy, ceiling, floor

    return u.xreplace({part: Dummy() for part in u.atoms(floor, ceiling)}).has(_x())


def _steps(search, expr, a, b, depth):
    """Between two steps every floor is a constant; the pieces are added exactly."""
    from step_sums import powers_and_floors, straight_floors

    from solving import ceiling, floor

    if not expr.has(floor, ceiling):
        return None
    x = _x()
    for formula in (
        lambda: straight_floors(expr, a, b, lambda f, *ends: search.value(f, *ends, depth + 1)),
        lambda: powers_and_floors(expr, a, b),
    ):
        with contextlib.suppress(Exception):
            if (found := formula()) is not None:
                return found
    expr = _floors_only(expr)
    inner = [part for part in expr.atoms(floor) if part.has(x) and not part.args[0].has(floor)]
    if not inner:
        return search.value(expr, a, b, depth + 1)
    if (b - a).is_finite:
        found = _finite_steps(search, expr, inner, a, b, depth)
        if found is not None:
            return found
    if len(inner) == 1:
        if not expr.atoms(floor) - set(inner):
            return _endless_steps(search, expr, inner[0], a, b)
        return _double_steps(expr, inner[0], a, b)
    return None


def _finite_steps(search, expr, inner, a, b, depth):
    import mpmath

    from solving import Dummy, Integer, ceiling, floor, lambdify, solve

    x = _x()
    cuts = {}
    for part in inner:
        u = part.args[0]
        ends = [u.subs(x, end) for end in (a, b)]
        if u.is_polynomial(x) and u.diff(x).is_number:
            inverse = None
        else:
            inverse = _inverse(u, a, b, solve, Dummy)
            if inverse is None or not all(end.is_finite for end in ends):
                return None
        low, high = sorted(ends, key=lambda v: v.evalf(30))
        first, last = int(floor(low)) + 1, int(floor(high))
        if last - first > MAX_STEPS:
            return None
        slope, offset = u.diff(x), u.subs(x, 0) if inverse is None else None
        for n in range(first, last + 1):
            point = (n - offset) / slope if inverse is None else inverse(n)
            if (
                a < point < b
                if point.is_Rational and a.is_Rational and b.is_Rational
                else (float(a) < float(point) < float(b))
            ):
                cuts.setdefault(_key(point), point)
        if len(cuts) > MAX_STEPS:
            return None
    ends = [a, *(cuts[key] for key in sorted(cuts)), b]
    names = {part: Dummy(f"n{i}", integer=True) for i, part in enumerate(inner)}
    general = expr.xreplace(names)
    nested = any(part.has(x) for part in general.atoms(floor, ceiling))
    primitive = None if nested else _primitive(general)
    if primitive is None and len(ends) > (400 if nested else 60):
        return None
    insides = {part: lambdify(x, part.args[0], "mpmath") for part in names}
    near = {_key(end): mpmath.mpf(str(end.evalf(45))) for end in ends}
    total, logs = Integer(0), {}
    for left, right in pairwise(ends):
        constants = {}
        places = near[_key(left)], near[_key(right)]
        for part, name in names.items():
            # The same value near both ends and in the middle: no step was missed.
            values = _step_values(insides[part], *places)
            if len(values) != 1 or None in values:
                return None
            constants[name] = values.pop()
        if primitive is None:
            piece = search.value(general.xreplace(constants), left, right, depth + 1)
            if piece is None:
                return None
        else:
            now = primitive.xreplace(constants)
            piece = now.subs(x, right) - now.subs(x, left)
        total += _set_aside_logs(piece, logs)
    if len(logs) > 200:
        logs = _with_perfect_powers(logs)
    if len(logs) > 200 and _log_runs(logs) > 20:
        # A sum of thousands of logarithms is a number, not a form to read.
        value = total.evalf(30) + sum(c.evalf(40) * _log_of(m) for m, c in logs.items())
        search.number = float(value)
        return None
    return total + _collected_logs(logs)


_INSIDE = (Fraction(1, 1000), Fraction(1, 2), Fraction(999, 1000))


def _log_of(m):
    from solving import Integer, log

    return log(Integer(m)).evalf(40)


def _key(point):
    return Fraction(int(point.p), int(point.q)) if point.is_Rational else float(point)


def _step_values(function, left, right):
    """The whole numbers floor(u) takes near both ends of a piece and in its middle."""
    import mpmath

    from solving import Integer

    found = set()
    with mpmath.workdps(40):
        for share in _INSIDE:
            value = function(left + (right - left) * share.numerator / share.denominator)
            if mpmath.im(value) or not mpmath.isfinite(value):
                return {None}
            found.add(Integer(int(mpmath.floor(mpmath.re(value)))))
    return found


def _primitive(expr):
    from solving import Integral, integrate

    found = integrate(expr, _x())
    return None if found.has(Integral) else found


def _inverse(u, a, b, solve, Dummy):
    """n -> the x in (a, b) with u(x) = n, for a u that only rises or only falls there."""
    from solving import oo

    x = _x()
    n = Dummy("n", positive=True)
    slope = u.diff(x)
    lo = float(a) if a.is_finite else -1e4
    hi = float(b) if b is not oo else max(1e4, 2 * lo)
    signs = set()
    for share in (0.001, 0.03, 0.17, 0.31, 0.5, 0.69, 0.83, 0.97, 0.999):
        value = slope.subs(x, lo + (hi - lo) * share).evalf(15)
        if not value.is_real:
            return None
        signs.add(value > 0)
    if len(signs) != 1:
        return None
    # Of the solutions such as -sqrt(n) and sqrt(n), the one that lies in the interval.
    inside = [u.subs(x, lo + (hi - lo) * share).evalf(20) for share in (0.29, 0.53, 0.81)]
    if not all(value.is_real for value in inside):
        return None
    for root in solve(u - n, x):
        places = [root.subs(n, value).evalf(20) for value in inside]
        if all(
            place.is_real and abs(float(place) - (lo + (hi - lo) * share)) < 1e-6 * (1 + hi - lo)
            for place, share in zip(places, (0.29, 0.53, 0.81), strict=True)
        ):
            return lambda value, root=root: root.subs(n, value)
    return None


def _endless_steps(search, expr, part, a, b):
    """One floor(u) with u monotone and endlessly many steps: a series in n."""
    from solving import Dummy, floor, limit, oo, solve

    x = _x()
    u = part.args[0]
    n = Dummy("n", positive=True, integer=True)
    if u.is_polynomial(x) and u.diff(x).is_number:
        roots = [(n - u.subs(x, 0)) / u.diff(x)]
    else:
        roots = [r for r in solve(u - n, x) if _inside(r, n, a, b)]
        if len(roots) != 1 or _inverse(u, a, b, solve, Dummy) is None:
            return None
    place = roots[0]
    primitive = _primitive(expr.xreplace({part: n}))
    if primitive is None:
        return None
    at_a, at_b = limit(u, x, a, "+"), limit(u, x, b, "-")
    rising = at_b is oo
    if not rising and at_a is not oo:
        return None
    near, far = (a, at_a) if rising else (b, at_b)
    start = floor(far)
    # The first piece runs from the finite end to the next step.
    first_step = place.subs(n, start + 1)
    first = primitive.subs(n, start)
    head = first.subs(x, first_step) - (
        first.subs(x, near) if near.is_finite else limit(first, x, near)
    )
    term = primitive.subs(x, place.subs(n, n + 1)) - primitive.subs(x, place)
    if not rising:
        head, term = -head, -term
    return _series(term, n, start + 1, head, search)


def _double_steps(expr, outer, a, b):
    """floor(v) with v depending on x and on floor(u): a double series.

    Its terms are added first over one index and then over the other,
    whichever order SymPy can do; the last sum is recognised.
    """
    from solving import Dummy, floor, limit, oo, solve

    x = _x()
    n, m = (Dummy(name, integer=True, positive=True) for name in "nm")
    u = outer.args[0]
    # Count the steps upwards: floor(u) is -1 - floor(-u) between them.
    for sense in (1, -1):
        level = n if sense == 1 else -1 - n
        if limit(sense * u, x, b, "-") is not oo and limit(sense * u, x, a, "+") is not oo:
            continue
        places = [r for r in solve(sense * u - n, x) if not r.has(x)]
        if len(places) != 1:
            return None
        cell = sorted((places[0], places[0].subs(n, n + 1)), key=lambda p: p.subs(n, 3).evalf())
        inside = expr.xreplace({outer: level})
        rest = [part for part in inside.atoms(floor) if part.has(x)]
        if len(rest) != 1:
            return None
        begins = limit(sense * u, x, a if limit(sense * u, x, b, "-") is oo else b)
        first = floor(begins)
        for turn in (1, -1):
            v = turn * rest[0].args[0]
            at_left, at_right = (
                limit(v.subs(n, 3), x, end.subs(n, 3), side)
                for end, side in zip(cell, "+-", strict=True)
            )
            if (at_right is oo) == (at_left is oo):
                continue
            far = cell[0] if at_right is oo else cell[1]
            start = floor(v.subs(x, far).simplify())
            roots = solve(v - m, x)
            if len(roots) != 1 or start.has(x):
                return None
            primitive = _primitive(inside.xreplace({rest[0]: m if turn == 1 else -1 - m}))
            if primitive is None:
                return None
            term = primitive.subs(x, roots[0].subs(m, m + 1)) - primitive.subs(x, roots[0])
            term = term if at_right is oo else -term
            return _double_series(term, (m, start), (n, first))
    return None


def _double_series(term, inner, outer):
    """The sum over inner, then outer; or the other way round when inner starts at a constant."""
    from solving import Integer, Sum, oo, powsimp, simplify, summation

    (_m, start), (n, _first) = inner, outer
    orders = [(inner, outer)]
    if not start.has(n):
        orders.append((outer, inner))
    for (i, i0), (j, j0) in orders:
        shifted = powsimp(term.subs(i, i + i0).expand())
        once = summation(shifted, (i, 0, oo))
        if once.is_Piecewise:
            once = once.args[0][0]
        if once.has(Sum) or once.has(oo):
            continue
        whole = _series(simplify(once), j, j0, Integer(0))
        if whole is not None:
            return whole
    return None


def _inside(root, n, a, b):
    from solving import oo

    values = [root.subs(n, k).evalf(20) for k in (5, 11)]
    low = float(a) if a.is_finite else -math.inf
    high = float(b) if b is not oo else math.inf
    return all(v.is_real and low <= float(v) <= high for v in values)


def _series(term, n, first, head, search=None):
    """``head`` plus the sum from ``first`` to infinity, or None. ``search`` keeps the number
    of a sum that has no name.

    The sum is added up to 30 digits and recognised, which takes milliseconds.
    SymPy's own summation is slower and can be wrong, so its result counts only
    when it equals that number.
    """
    import mpmath
    from value_recognition import closed_form, read_form

    from solving import Integral, Sum, cancel, oo, simplify, summation

    number = _added_up(term, n, first)
    if number is None:
        return None
    with mpmath.workdps(45):
        whole = number + mpmath.mpmathify(head.evalf(45))
        text = closed_form(whole)
    if text is not None:
        return read_form(text)
    if search is not None and mpmath.isfinite(whole) and not mpmath.im(whole):
        search.number = float(mpmath.re(whole))
    plain = cancel(term) if term.is_rational_function(n) else simplify(term)
    if not term.is_rational_function(n) and plain.count_ops() >= 12:
        return None
    found = summation(plain, (n, first, oo))
    if found.has(Sum, Integral) or not _is_value(found):
        return None
    if abs(complex(found.evalf(25)) - complex(number)) > 1e-15 * (1 + abs(complex(number))):
        return None
    return simplify(head + found)


def _added_up(term, n, first):
    """The sum to 30 digits, by two extrapolations that agree, or None."""
    import mpmath

    from solving import lambdify

    function = lambdify(n, term, "mpmath")
    values = []
    for digits in (45, 60):
        with mpmath.workdps(digits):
            values.append(mpmath.nsum(lambda k: function(mpmath.mpf(k)), [int(first), mpmath.inf]))
    with mpmath.workdps(45):
        if not mpmath.isfinite(values[1]) or abs(values[0] - values[1]) > mpmath.mpf(10) ** -30 * (
            1 + abs(values[1])
        ):
            return None
        return values[1]


def _set_aside_logs(piece, logs):
    """Collect c*log(m) for whole m, so thousands of logarithms become one factorial."""
    from solving import Add, Integer, expand_log, log

    if not piece.has(log):
        return piece
    rest = []
    for term in Add.make_args(expand_log(piece.expand(), force=True)):
        c, part = term.as_coeff_Mul()
        if isinstance(part, log) and part.args[0].is_Integer and part.args[0] > 0:
            m = int(part.args[0])
            logs[m] = logs.get(m, Integer(0)) + c
        else:
            rest.append(term)
    return Add(*rest)


def _with_perfect_powers(logs):
    """The same sum with log(4), log(8) and log(9) again, which SymPy wrote as 2*log(2) and so on.

    Without them the logarithms of 2 to 2021 do not look like log(2021!).
    """
    from collections import Counter

    common = Counter(logs.values()).most_common(1)[0][0]
    low, high = min(logs), max(logs)
    out, powers = dict(logs), set()
    for base in range(2, math.isqrt(high) + 1):
        if base in powers:
            continue
        power, k = base * base, 2
        while power <= high:
            powers.add(power)
            if power >= low and power not in logs:
                out[power] = common
                out[base] = out.get(base, 0) - k * common
            power, k = power * base, k + 1
    return out


def _log_runs(logs):
    """How many terms ``_collected_logs`` leaves: 2021 logarithms can be one factorial."""
    kept = sorted(m for m, c in logs.items() if c and m > 1)
    return 1 + sum(n != m + 1 or logs[n] != logs[m] for m, n in pairwise(kept))


def _collected_logs(logs):
    from solving import Integer, log, loggamma

    total, run = Integer(0), []
    for m in [*sorted(m for m, c in logs.items() if c and m > 1), None]:
        if run and (m is None or m != run[-1] + 1 or logs[m] != logs[run[0]]):
            if len(run) > 4:
                total += logs[run[0]] * (loggamma(Integer(run[-1] + 1)) - loggamma(Integer(run[0])))
            else:
                total += sum(logs[k] * log(Integer(k)) for k in run)
            run = []
        if m is not None:
            run.append(m)
    return total


# The whole line.


def _whole_line(search, expr, a, b, depth):
    """F(x - 1/x) has the integral of F: also with more poles, a slope, and cot or tan.

    phi = c*x + d - sum(p/(x - q)) - sum(P*cot(r*x + s)) with p, P > 0 takes
    every value once in each of its branches, and the lengths of x with phi in
    a small interval du add up to du/c (Boole, Glasser).
    """
    from solving import Dummy, oo

    x = _x()
    if a != -oo or b is not oo:
        if a == 0 and b is oo and _is_even(expr):
            whole = _whole_line(search, expr, -oo, oo, depth)
            return None if whole is None else whole / 2
        return None
    u = Dummy("u", real=True)
    for shape, inner in _inner_functions(expr):
        for phi, outer in ((inner, u), (1 / inner, 1 / u)):
            slope = _boole_slope(phi)
            if slope is None:
                continue
            function = shape.subs(inner, outer)
            if function.has(x):
                continue
            from solving import cancel, simplify

            plain = simplify(cancel(function)) if function.is_rational_function(u) else function
            found = search.value(plain.subs(u, x), -oo, oo, depth + 1)
            if found is not None:
                return found / slope
    return None


def _is_even(expr):
    x = _x()
    return (expr.subs(x, -x, simultaneous=True) - expr).expand() == 0


def _inner_functions(expr):
    """(formula, phi): sums that could be phi, longest first, and the root of a hidden square."""
    from antiderivative_rules import square_root

    from solving import Abs, Add, cos, cot, csc, exp, expand, sec, sech, sin, tan, tanh

    x = _x()
    found = {part for part in expr.atoms(Add) if part.has(x)}
    # A quotient such as (x^2 - 1)/(x^3 - 4x) is a sum of simple poles too.
    found |= {
        part.args[0]
        for part in expr.atoms(Abs, sin, cos, exp, tanh, sech)
        if part.args[0].is_rational_function(x) and part.has(x)
    }
    if expr.has(cot) or expr.has(tan):
        # x^2 - 2x cot(x) + csc(x)^2 is (x - cot(x))^2 + 1.
        for total in list(found):
            plain = total.subs({csc(x) ** 2: 1 + cot(x) ** 2, sec(x) ** 2: 1 + tan(x) ** 2})
            root = square_root(expand(plain) - 1)
            if root is not None:
                yield expr.xreplace({total: root**2 + 1}), root
    for part in sorted(found, key=lambda part: -part.count_ops()):
        yield expr, part


def _boole_slope(phi):
    """c > 0 when phi has the form of ``_whole_line`` (or its negative), else None."""
    from solving import Integer, Poly, apart, cot, tan

    x = _x()
    waves = [part for part in phi.atoms(cot, tan) if part.has(x)]
    rest, direction = phi, []
    for wave in waves:
        c = phi.coeff(wave)
        if c == 0 or c.has(x) or not wave.args[0].diff(x).is_number:
            return None
        rest = (rest - c * wave).expand()
        rate = wave.args[0].diff(x)
        direction.append(-c * rate if isinstance(wave, cot) else c * rate)
    if not rest.is_rational_function(x):
        return None
    slope = Integer(0)
    for term in apart(rest.together(), x).as_ordered_terms():
        top, bottom = term.as_numer_denom()
        if not bottom.has(x):
            linear = Poly(term, x)
            if linear.degree() > 1:
                return None
            slope += linear.coeff_monomial(x)
            continue
        lower, upper = Poly(bottom, x), Poly(top, x)
        if lower.degree() == 1 and upper.degree() == 0:
            direction.append(-upper.LC() / lower.LC())
        elif lower.degree() == 2 and _simple_real_poles(upper, lower, direction):
            continue
        else:
            return None
    if slope == 0 or not all(value.is_real and (value > 0) == (slope > 0) for value in direction):
        return None
    return abs(slope)


def _simple_real_poles(upper, lower, direction):
    from solving import roots

    x = _x()
    places = roots(lower)
    if len(places) != 2 or not all(place.is_real for place in places):
        return False
    for place in places:
        direction.append(-(upper.as_expr() / lower.as_expr().diff(x)).subs(x, place))
    return True


def _arctangent_jumps(search, expr, a, b, depth):
    """g'/(1 + g^2): atan(g) at the ends, plus pi for every pole of g that is crossed.

    Also (A'B - AB')/(A^2 + B^2), with g = A/B and poles at the zeros of B.
    """
    from antiderivative_rules import constant_ratio, square_root

    from solving import Add, Interval, Pow, solveset

    x = _x()
    sums = {expr.as_numer_denom()[1]}
    sums |= {part.base for part in expr.atoms(Pow) if part.exp == -1}
    for total in sums:
        if not isinstance(total, Add) or not total.has(x):
            continue
        for term in total.args:
            first, second = square_root(term), square_root(total - term)
            if first is None or second is None:
                continue
            g = second / first
            ratio = constant_ratio(expr, g.diff(x) / (1 + g**2))
            if not ratio:
                continue
            for h, sense in ((g, 1), (1 / g, -1)):
                poles = solveset(h.together().as_numer_denom()[1], x, Interval.open(a, b))
                if not poles.is_FiniteSet:
                    continue
                jumps = 0
                for pole in poles:
                    left, right = _arctangent(h, pole, "-"), _arctangent(h, pole, "+")
                    jumps += left - right
                ends = _arctangent(h, b, "-") - _arctangent(h, a, "+")
                return ratio * sense * (ends + jumps)
    return None


def _arctangent(h, point, side):
    """The one-sided limit of atan(h)."""
    from solving import Integer, atan, limit, pi

    x = _x()
    if point.is_infinite:
        near = Integer(10) ** 40 * (1 if point > 0 else -1)
    else:
        near = point + Integer(10) ** -40 * (1 if side == "+" else -1)
    value = h.subs(x, near).evalf(30)
    if value.is_real and abs(value) > 10**12:
        return pi / 2 if value > 0 else -pi / 2
    if value.is_real and abs(value) < Integer(10) ** -12:
        return Integer(0)
    return limit(atan(h), x, point, side)


def _waves_over_power(search, expr, a, b, depth):
    """sin(x)sin(2x)sin(3x)/x^3 on [0, oo) from its waves, when the powers at 0 cancel."""
    from solving import Integer, Rational, cos, factorial, log, oo, pi, sign, sin
    from solving.simplify.fu import TR8

    x = _x()
    if a != 0 or b is not oo or not expr.has(sin, cos):
        return None
    top, bottom = expr.as_numer_denom()
    scale, n = bottom.as_coeff_exponent(x)
    if scale.has(x) or not n.is_Integer or not 1 <= n <= 12:
        return None
    from solving import Add, expand_mul

    waves, constant = {}, Integer(0)
    for term in Add.make_args(expand_mul(TR8(expand_mul(top)))):
        c, part = term.as_independent(x)
        if part == 1:
            constant += c
            continue
        if not isinstance(part, (sin, cos)) or part.args[0].subs(x, 0) != 0:
            return None
        rate = part.args[0].diff(x)
        if not rate.is_Rational or c.has(x):
            return None
        key = (type(part), abs(rate))
        waves[key] = waves.get(key, 0) + (c * sign(rate) if isinstance(part, sin) else c)
    kinds = {kind for (kind, _rate), c in waves.items() if c}
    if len(kinds) != 1:
        return None
    kind = kinds.pop()
    # The expansion at 0 must start at x^n, or the integral diverges there.
    lowest = 0 if kind is cos else 1
    for power in range(lowest, int(n), 2):
        total = sum(c * rate**power for (_k, rate), c in waves.items())
        if (total + (constant if power == 0 else 0)) != 0:
            return None
    if kind is sin and constant != 0:
        return None
    odd = kind is sin
    if (int(n) % 2 == 1) == odd:
        side = (-1) ** ((int(n) - 1) // 2 if odd else int(n) // 2)
        total = sum(c * rate ** (n - 1) for (_k, rate), c in waves.items())
        return side * pi / (2 * factorial(n - 1)) * total / scale
    side = (-1) ** (int(n) // 2 if odd else (int(n) + 1) // 2)
    total = sum(c * rate ** (n - 1) * log(rate) for (_k, rate), c in waves.items())
    return side * Rational(1, factorial(n - 1)) * total / scale


def _residues(search, expr, a, b, depth):
    """A rational function times cos(wx) or sin(wx) over the whole line."""
    from solving import I, Poly, cos, exp, im, oo, pi, re, roots, simplify, sin

    x = _x()
    half = a == 0 and b is oo and _is_even(expr)
    if not half and not (a == -oo and b is oo):
        return None
    waves = expr.atoms(sin, cos)
    if len(waves) != 1:
        return None
    wave = waves.pop()
    rate, shift = wave.args[0].diff(x), wave.args[0].subs(x, 0)
    rational = (expr / wave).cancel()
    if rate.has(x) or shift.has(x) or not rational.is_rational_function(x) or rate == 0:
        return None
    if rate < 0:
        return None
    top, bottom = (Poly(part, x) for part in rational.as_numer_denom())
    if bottom.degree() <= top.degree():
        return None
    total = 0
    places = roots(bottom)
    if sum(places.values()) != bottom.degree():
        return None
    for place, order in places.items():
        height = im(place)
        if height.is_zero or height.is_zero is None:
            return None
        if height < 0:
            continue
        if order != 1:
            return None
        slope = bottom.as_expr().diff(x).subs(x, place)
        total += top.as_expr().subs(x, place) * exp(I * rate * place) / slope
    whole = (2 * pi * I * total * exp(I * shift)).expand(complex=True)
    value = simplify(re(whole) if isinstance(wave, cos) else im(whole))
    return value / 2 if half else value


def _logarithm_substitution(search, expr, a, b, depth):
    """u = log(x) for x*f(x) that depends on log(x) alone."""
    from solving import Dummy, limit, log

    x = _x()
    if not expr.has(log) or a < 0:
        return None
    u = Dummy("u", real=True)
    inner = (expr * x).simplify().subs(log(x), u)
    if inner.has(x):
        return None
    ends = [limit(log(x), x, end, side) for end, side in ((a, "+"), (b, "-"))]
    return search.value(inner.subs(u, x), *ends, depth + 1)


def _tangent_substitution(search, expr, a, b, depth):
    """u = tan(x) for a formula in tan(x) alone, on [0, pi/2] or [-pi/2, pi/2]."""
    from solving import Dummy, Integer, cancel, cos, cot, csc, oo, pi, sec, sin, tan

    x = _x()
    if (a, b) not in ((Integer(0), pi / 2), (-pi / 2, pi / 2)) or not expr.has(tan, cot, sec, csc):
        return None
    u = Dummy("u", positive=True)
    changed = (
        expr.subs({cot(x): 1 / u, tan(x): u})
        .subs({sec(x) ** 2: 1 + u**2, csc(x) ** 2: 1 + 1 / u**2})
        .subs({cos(x) ** 2: 1 / (1 + u**2), sin(x) ** 2: u**2 / (1 + u**2)})
    )
    if changed.has(x):
        return None
    inner = (changed / (1 + u**2)).subs(u, x)
    inner = cancel(inner) if inner.is_rational_function(x) else inner.simplify()
    if inner.has(sin(1 / x**2)) and not a:
        inner = (inner.subs(x, 1 / x) / x**2).simplify()
    return search.value(inner, -oo if a else a, oo, depth + 1)


def _beta(search, expr, a, b, depth):
    """x^p*(1 - x^q)^r on [0, 1] and x^p/(1 + x^q)^r on [0, oo) by the beta function."""
    from solving import Integer, Mul, Pow, gamma, gammasimp, oo

    x = _x()
    if a != 0 or (b != 1 and b is not oo):
        return None
    coefficient, p, power = Integer(1), Integer(0), None
    for part in Mul.make_args(expr):
        base, exponent = part.as_base_exp()
        if not part.has(x):
            coefficient *= part
        elif base == x and exponent.is_Rational:
            p += exponent
        elif isinstance(base, (Pow,)) or power is not None or not base.is_Add:
            return None
        else:
            power = (base, exponent)
    if power is None or not power[1].is_Rational:
        return None
    base, r = power
    constant = base.subs(x, 0)
    slope, q = (base - constant).as_coeff_exponent(x)
    if constant != 1 or slope != (-1 if b == 1 else 1) or not (q.is_Rational and q > 0):
        return None
    first = (p + 1) / q
    second = r + 1 if b == 1 else -r - first
    if first <= 0 or second <= 0:
        return None
    return coefficient * gammasimp(gamma(first) * gamma(second) / gamma(first + second)) / q


def _shifted_difference(search, expr, a, b, depth):
    """G(x + 1) - G(x) over the whole line, for waves in 2^x, 3^x and the like.

    The integral up to X is that of G over [X, X + 1], so only the mean of G
    far out and its value at -oo are left.
    """
    from solving import Dummy, Pow, cos, oo, sin

    x = _x()
    if a != -oo or b is not oo or not expr.has(sin, cos):
        return None
    bases = sorted({p for p in expr.atoms(Pow) if p.exp == x and p.base.is_Integer}, key=str)
    if not 1 <= len(bases) <= 2:
        return None
    names = [Dummy(f"t{i}", real=True) for i in range(len(bases))]
    plain = expr.xreplace(dict(zip(bases, names, strict=True)))
    if plain.has(x):
        return None
    waves = _fourier(plain, names)
    if waves is None or waves.pop((0,) * len(names), 0) != 0:
        return None
    factors, total = [int(p.base) for p in bases], 0
    while waves:
        key = next(iter(waves))
        # Back to the start of the chain k, 2k, 4k, ...
        while all(k % f == 0 for k, f in zip(key, factors, strict=True)):
            key = tuple(k // f for k, f in zip(key, factors, strict=True))
        running = 0
        for _ in range(12):
            running -= waves.pop(key, 0)
            total += running
            key = tuple(k * f for k, f in zip(key, factors, strict=True))
        if running != 0:
            return None
    return -total


def _fourier(expr, names):
    """{(p, q): coefficient} of e^(i(p*t + q*s)) for a polynomial in sines and cosines."""
    from solving import I, Mul, Pow, Rational, cos, exp, expand, sin

    changed = expr.replace(cos, lambda u: (exp(I * u) + exp(-I * u)) / 2)
    changed = changed.replace(sin, lambda u: (exp(I * u) - exp(-I * u)) / (2 * I))
    out = {}
    for term in expand(changed).as_ordered_terms():
        coefficient, key = Rational(1), [0] * len(names)
        for part in Mul.make_args(term):
            if isinstance(part, exp) or (isinstance(part, Pow) and part.base.func is exp):
                angle = (
                    part.args[0] if isinstance(part, exp) else part.base.args[0] * part.exp
                ) / I
                for i, name in enumerate(names):
                    rate = angle.diff(name)
                    if not rate.is_Integer:
                        return None
                    key[i] += int(rate)
            elif part.is_number:
                coefficient *= part
            else:
                return None
        out[tuple(key)] = out.get(tuple(key), 0) + coefficient
    return {k: v for k, v in out.items() if v != 0}


def _across_tangents(primitive, expr, a, b):
    """The limits taken between the poles of tan(x) in the primitive, where it jumps."""
    from numeric_methods import find_symbolic_singularities

    from solving import cos, limit, tan

    x = _x()
    if not primitive.has(tan) or not (b - a).is_finite:
        return None
    cuts = {}
    for wave in primitive.atoms(tan):
        for point in find_symbolic_singularities(
            1 / cos(wave.args[0]), float(a), float(b), symbolic=True
        ):
            if float(a) < float(point) < float(b):
                cuts.setdefault(round(float(point), 12), point)
    if not 0 < len(cuts) <= 24:
        return None
    total = 0
    for left, right in pairwise([a, *(cuts[key] for key in sorted(cuts)), b]):
        total += limit(primitive, x, right, "-") - limit(primitive, x, left, "+")
    return total if _is_value(total) and agrees(total, expr, a, b) else None


def _antiderivative(search, expr, a, b, depth):
    """One of the calculator's own antiderivatives, when its difference is the integral."""
    from antiderivative_rules import find_antiderivative

    from solving import Function, Pow, ceiling, floor, limit

    if depth > 1 or expr.count_ops() > 80 or expr.has(floor, ceiling):
        return None
    primitive = find_antiderivative(expr)
    if primitive is None:
        return None
    x = _x()
    value = limit(primitive, x, b, "-") - limit(primitive, x, a, "+")
    if not _is_value(value):
        return None
    # It may jump inside the interval: then only a number that agrees will do.
    verdict = agrees(value, expr, a, b)
    smooth = not primitive.has(Function) and all(
        part.exp.is_Integer and part.exp > 0 and part.base.is_polynomial(x)
        for part in primitive.atoms(Pow)
        if part.has(x)
    )
    if verdict or (verdict is None and smooth):
        return value
    return _across_tangents(primitive, expr, a, b)


RULES = (
    _odd,
    _steps,
    _root_of_square,
    _sums_to_products,
    _whole_periods,
    _shrinking_waves,
    _frullani,
    _beta,
    _full_turn,
    _waves_over_power,
    _arctangent_jumps,
    _whole_line,
    _residues,
    _reflection,
    _inversion,
    _even_part,
    _pieces,
    _tangent_substitution,
    _logarithm_substitution,
    _shifted_difference,
    _antiderivative,
)

__all__ = ["agrees", "exact_value", "search"]
