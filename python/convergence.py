"""Whether an integral converges at one end, by theorems instead of samples.

The integrand is given in the distance ``h`` from the end, with ``dx`` already turned into
``dh``, so the question is always whether the integral of f(h) from 0 is finite.

1. A formula made of powers, exponentials and logarithms keeps its sign near 0, and it can
   be compared with 1/h, 1/(h log h) and 1/(h log(h)^2) by exact limits.
2. A wave phi(h) w(u(h)), with w periodic and u endless, has the partial integrals of
   psi(u) w(u) du with psi = phi/u'. If psi does not tend to 0, neither do the areas of the
   waves: it diverges. If it does, w without its mean converges (Dirichlet), and the mean
   leaves the integral of phi.
3. A sum converges when its parts do, and diverges when exactly one part does.
4. Waves inside a formula, as in 1/(x^2 + sin(x)), lie between -1 and 1. Where the formula is
   monotonic in each of them it lies between its values for those ends, which have no waves
   and are decided by 1.
   With a square of a wave as a factor the bounds are taken for the rest only.
5. A small wave, as in ln(1 + sin(x)/sqrt(x)), is expanded in its powers. The terms are
   decided by 2 and the remainder by 4.

Where none of these applies the answer is None. It is never a guess.
"""

from __future__ import annotations

import math

CONVERGES, WAVES, DIVERGES = "convergent", "conditional", "divergent"
# For one limit, and for one end.
LIMIT_SECONDS = 0.5
END_SECONDS = 1.2


def decide(f, h) -> str | None:
    """CONVERGES, WAVES (it converges because waves cancel), DIVERGES or None."""
    from time_limits import time_limit

    found = None
    with time_limit(END_SECONDS, nested=True):
        try:
            found = _decide(f, h, 0)
        except Exception:
            found = None
    return found


def _decide(f, h, depth):
    from solving import Add, factor_terms

    f = beside(f, h)
    if f is None or f.has(h) is False:
        return None if f is None else CONVERGES
    if not _endless_waves(f, h) and not _steps(f):
        return _smooth(f, h)
    found = _wave(f, h)
    if found is None:
        found = _between(f, h)
    if found is None and depth <= 1:
        found = _squeezed(f, h, depth)
    if found is not None or depth > 1:
        return found
    for form in (f, factor_terms(f), f.expand()):
        if isinstance(form, Add) and len(form.args) <= 6:
            parts = [_decide(part, h, depth + 1) for part in form.args]
            if None in parts:
                continue
            if DIVERGES not in parts:
                return WAVES if WAVES in parts else CONVERGES
            if parts.count(DIVERGES) == 1:
                return DIVERGES
    return _expanded(f, h) if depth == 0 else None


# Case 4: a formula between its values for the ends of its waves.

MOST_WAVES = 5


def _with_marks(f, h, share=None):
    """f with each wave, wherever it stands, as a mark of its own, and the ends of each mark.
    That every place has its own mark only widens the bounds, and a formula made of monotonic
    parts is monotonic in a mark that stands once. ``share`` is a number between 0 and 1.
    None for a wave that has no bounds."""
    from solving import Abs, Dummy, Pow, cos, sin

    ends = {}

    def wave(part):
        return isinstance(part, (sin, cos)) and part.has(h)

    def mark(low):
        found = Dummy("w", real=True)
        ends[found] = (low, 1)
        return found

    def walk(part):
        if part == share:
            return mark(0)
        if not part.has(h) and (share is None or not part.has(share)):
            return part
        if isinstance(part, Pow) and part.exp.is_Integer and part.exp > 0 and wave(part.base):
            return mark(0 if part.exp % 2 == 0 else -1)
        if (
            isinstance(part, Pow)
            and part.exp.is_number
            and part.exp.is_positive
            and isinstance(part.base, Abs)
            and wave(part.base.args[0])
        ):
            return mark(0)
        if isinstance(part, Abs) and wave(part.args[0]):
            return mark(0)
        if wave(part):
            return mark(-1)
        if not part.args:
            return part
        return part.func(*(walk(arg) for arg in part.args))

    marked = walk(f)
    if _endless_waves(marked, h) or _steps(marked) or not 0 < len(ends) <= MOST_WAVES:
        return None
    return marked, ends


def _corners(ends):
    from itertools import product

    marks = list(ends)
    return [dict(zip(marks, chosen, strict=True)) for chosen in product(*ends.values())]


def _monotonic(part, ends, h) -> bool:
    """Whether ``part`` rises or falls all the way in each mark, close enough to h = 0."""
    from solving import Add, Mul, Pow, asinh, atan, exp, log, sinh, tanh

    if not any(part.has(mark) for mark in ends) or part in ends:
        return True
    if not all(_monotonic(arg, ends, h) for arg in part.args):
        return False
    if isinstance(part, (Add, Mul, exp, atan, tanh, sinh, asinh)):
        return True
    if isinstance(part, Pow) and not any(part.exp.has(mark) for mark in ends):
        whole = part.exp.is_Integer and part.exp > 0 and part.exp % 2 == 1
        return whole or _one_sign(part.base, ends, h) is not None
    if isinstance(part, log):
        return _one_sign(part.args[0], ends, h) == 1
    return False


def _one_sign(part, ends, h):
    """1 or -1 when ``part`` has that sign near h = 0 whatever the waves are."""
    used = {mark: values for mark, values in ends.items() if part.has(mark)}
    signs = {_sign_near(part.xreplace(corner), h) for corner in _corners(used)}
    return signs.pop() if len(signs) == 1 else None


def _between(f, h):
    """Case 4. It converges when all its bounds do, and diverges when all of them do on the
    same side of 0."""
    found = _with_marks(f, h)
    if found is None:
        return None
    marked, ends = found
    if not _monotonic(marked, ends, h):
        return None
    verdicts, signs = set(), set()
    for corner in _corners(ends):
        bound = marked.xreplace(corner)
        verdicts.add(CONVERGES if bound == 0 else _smooth(bound, h))
        if len(verdicts) > 1 or None in verdicts:
            return None
        signs.add(_sign_near(bound, h))
    if verdicts == {CONVERGES}:
        return CONVERGES
    return DIVERGES if signs in ({1}, {-1}) else None


def _squeezed(f, h, depth):
    """sin(u)^2 / (u^(1/4) + sin(u) + 4) lies between sin(u)^2 / (u^(1/4) + 5) and
    sin(u)^2 / (u^(1/4) + 3), which case 2 decides."""
    from solving import Mul, Pow, cos, sin

    square, rest = [], []
    for factor in Mul.make_args(f):
        even = isinstance(factor, Pow) and factor.exp.is_Integer and factor.exp % 2 == 0
        even = even and factor.exp > 0 and isinstance(factor.base, (sin, cos))
        (square if even and factor.has(h) else rest).append(factor)
    if not square or (found := _with_marks(Mul(*rest), h)) is None:
        return None
    marked, ends = found
    if not _monotonic(marked, ends, h) or _one_sign(marked, ends, h) is None:
        return None
    verdicts = {_decide(Mul(*square, marked.xreplace(end)), h, depth + 1) for end in _corners(ends)}
    return verdicts.pop() if len(verdicts) == 1 else None


def _sign_near(f, h):
    """The sign that a formula without waves has from some point on."""
    from solving import sign

    end = _limit(f, h)
    if end is not None and (end.is_extended_positive or end.is_extended_negative):
        return 1 if end.is_extended_positive else -1
    for power in (1, 2, 4):
        # f tends to 0, or the limit is unknown: f times a large power does not.
        end = _limit(f / h**power, h)
        if end is not None and (end.is_extended_positive or end.is_extended_negative):
            return int(sign(end))
    return None


# Case 5: powers of a small wave.

MOST_POWERS = 7


def _expanded(f, h):
    from solving import Dummy, cos, factorial, sin

    small = Dummy("e", real=True)
    waves = [wave for wave in f.atoms(sin, cos) if wave.has(h)]
    if not waves or _steps(f):
        return None
    scaled = f.xreplace({wave: small * wave for wave in waves})
    parts, order = [], scaled
    for power in range(MOST_POWERS):
        term = order.subs(small, 0) / factorial(power)
        if term != 0:
            verdict = _decide(term, h, 2)
            if verdict is None:
                return None
            parts.append(verdict)
        order = order.diff(small)
        # The remainder: this derivative somewhere between no wave and the whole one.
        if parts and _remainder_converges(order, small, h):
            if DIVERGES not in parts:
                return WAVES if WAVES in parts else CONVERGES
            return DIVERGES if parts.count(DIVERGES) == 1 else None
    return None


def _remainder_converges(order, small, h) -> bool:
    from solving import factor_terms, together

    for form in (order, factor_terms(together(order))):
        found = _with_marks(form, h, small)
        if found is None:
            continue
        marked, ends = found
        if _monotonic(marked, ends, h) and all(
            bound == 0 or _smooth(bound, h) == CONVERGES
            for bound in (marked.xreplace(corner) for corner in _corners(ends))
        ):
            return True
    return False


def _limit(f, h):
    """The limit at 0+, or None when it cannot be found quickly."""
    from time_limits import time_limit

    from solving import AccumBounds, Limit, limit, nan, zoo

    value = None
    with time_limit(LIMIT_SECONDS, nested=True):
        try:
            value = limit(f, h, 0, "+")
        except Exception:
            value = None
    if value is None or value in (nan, zoo) or value.has(Limit, AccumBounds, h):
        return None
    return value


def _is_zero(value):
    if value.is_zero is not None:
        return value.is_zero
    return abs(value.evalf(30)) < 1e-20


def _finite(value) -> bool:
    from solving import oo

    return value not in (oo, -oo) and not value.has(oo, -oo)


def _smooth(f, h):
    """Case 1: the comparison with the borderline of convergence."""
    from solving import log

    if not _real_near(f, h):
        return None
    first = _limit(h * f, h)
    if first is None:
        return None
    if not _is_zero(first):
        return DIVERGES
    second = _limit(h * f * log(h) ** 2, h)
    if second is not None and _finite(second):
        return CONVERGES
    between = _limit(h * f * log(h), h)
    if between is None:
        return None
    if not _is_zero(between):
        return DIVERGES
    twice = log(-log(h))
    last = _limit(h * f * log(h) * twice, h)
    if last is not None and not _is_zero(last):
        return DIVERGES
    last = _limit(h * f * log(h) * twice**2, h)
    return CONVERGES if last is not None and _finite(last) else None


def _real_near(f, h) -> bool:
    for distance in ("1e-3", "1e-7", "1e-13"):
        value = f.evalf(20, subs={h: distance}, maxn=200)
        if value.is_real is False or not value.is_number:
            return False
    return True


def _trigonometric():
    from solving import cos, cot, csc, sec, sin, tan

    return sin, cos, tan, cot, sec, csc


def _endless_waves(f, h) -> list:
    """The arguments of sin, cos and the like that tend to infinity at 0."""
    found = []
    for wave in f.atoms(*_trigonometric()):
        inside = wave.args[0]
        if inside.has(h):
            end = _limit(inside, h)
            if end is None or not _finite(end):
                found.append(inside)
    return found


def _steps(f) -> bool:
    from solving import Abs, ceiling, floor, sign

    return f.has(floor, ceiling, sign, Abs)


def _wave(f, h):
    """Case 2: f = phi(h) w(u(h)) with a periodic w."""
    from solving import Dummy, Mul, ceiling, floor

    u = Dummy("u", real=True)
    phases = _endless_waves(f, h) + [
        part.args[0] for part in f.atoms(floor, ceiling) if part.args[0].has(h)
    ]
    if not phases:
        return None
    base = phases[0]
    if base.has(floor, ceiling):
        return None
    ratios = [(phase / base).simplify() for phase in phases]
    if not all(ratio.is_Rational for ratio in ratios):
        return _step_as_factor(f, h)
    slope = base.diff(h)
    if _limit(1 / base, h) != 0:
        return None
    smooth, periodic = [], []
    for factor in Mul.make_args(f):
        if any(factor.has(part) for part in _roughness(factor, h)):
            inside = factor.xreplace(
                {phase: ratio * u for phase, ratio in zip(phases, ratios, strict=True)}
            )
            inside = inside.subs(base, u)
            if inside.has(h):
                return _step_as_factor(f, h)
            periodic.append(inside)
        else:
            smooth.append(factor)
    shape = _shape(Mul(*periodic), u, ratios, bool(f.atoms(floor, ceiling)))
    if shape is None:
        return _step_as_factor(f, h)
    mean = shape
    phi = Mul(*smooth)
    psi = _limit(phi / slope, h)
    if psi is None:
        return None
    if not _is_zero(psi):
        return DIVERGES
    if mean:
        return _smooth(phi, h)
    return WAVES


def _roughness(factor, h):
    from solving import ceiling, floor

    return [part for part in factor.atoms(*_trigonometric(), floor, ceiling) if part.has(h)]


def _shape(w, u, ratios, steps):
    """Whether the periodic function has a mean other than 0; None if it is not periodic,
    not bounded or constantly 0."""
    import own_precision

    from solving import Dummy, ceiling, floor

    mpmath = own_precision.context(25)
    # u + cos(u) is not periodic, however small its first part is.
    parts = w.atoms(*_trigonometric()) or w.atoms(floor, ceiling)
    rest = w.xreplace({part: Dummy("wave") for part in parts})
    if rest.has(u) and not steps:
        return None

    denominator = math.lcm(*(int(ratio.q) for ratio in ratios))
    try:
        function = own_precision.function(u, w, 25)
        period = mpmath.mpf(denominator) * (1 if steps else 2 * mpmath.pi)
        fine = own_precision.context(80)
        exact_period = fine.mpf(denominator) * (1 if steps else 2 * fine.pi)
        if steps and w.has(*_trigonometric()):
            return None
        # Off the grid of any likely jump.
        shift, count = mpmath.mpf("0.0137213") * period, 512
        values = [mpmath.mpmathify(function(shift + period * k / count)) for k in range(count)]
        again = [
            mpmath.mpmathify(function(shift + period * (k / mpmath.mpf(count) + 7)))
            for k in range(0, count, 37)
        ]
        size = max(abs(value) for value in values)
        if any(mpmath.im(value) for value in values) or not mpmath.isfinite(size):
            return None
        if size == 0 or size > 1e4:
            return None
        pairs = zip(values[::37], again, strict=True)
        if any(abs(one - two) > 1e-12 * size for one, two in pairs):
            return None
        breaks = [period * k / 16 for k in range(17)]
        mean = mpmath.quad(function, breaks) / period
    except Exception:
        return None
    if abs(mean) > 1e-6 * size:
        return True
    if abs(mean) < 1e-15 * size:
        # atan(sin(u)) + 10^-20 has a mean. Without one, there is a reason for it.
        return False if _cancels(w, u, exact_period) else None
    # Between them is a small mean, as in sin(u) + 10^-7, or the error at an unseen corner.
    return True if w.is_polynomial(*w.atoms(*_trigonometric())) else None


def _cancels(w, u, period) -> bool:
    """Whether the mean over a period is exactly 0: by the constant term of a polynomial in
    waves, or because w is odd about some point or changes its sign after half a period."""
    import own_precision

    from solving import cos, exp, expand, sin

    waves = w.atoms(*_trigonometric())
    if w.atoms(sin, cos) == waves and w.is_polynomial(*waves):
        constant = expand(w.rewrite(exp)).as_independent(u, as_Add=True)[0]
        return constant.simplify() == 0
    mpmath = own_precision.context(80)
    function, tiny = own_precision.function(u, w, 80), mpmath.mpf(10) ** -65
    places = [period * mpmath.mpf(k) / 9.37 for k in range(1, 7)]

    def vanish(pairs):
        return all(abs(function(one) + function(two)) < tiny for one, two in pairs)

    shifts = [part.args[0].subs(u, 0) for part in waves]
    centres = [period * k / 8 for k in range(8)]
    centres += [-mpmath.mpf(str(shift.evalf(80))) for shift in shifts if shift.is_number]
    try:
        return vanish((x, x + period / 2) for x in places) or any(
            vanish((c + x, c - x) for x in places) for c in centres
        )
    except Exception:
        return False


def _step_as_factor(f, h):
    """floor(g) or ceil(g) as a factor, with g endless: g without its fractional part."""
    from solving import Abs, Mul

    for factor in Mul.make_args(f):
        base, power = factor.as_base_exp()
        inside = _without_fraction(base.args[0] if isinstance(base, Abs) else base)
        if inside is None or not power.is_number:
            continue
        end = _limit(1 / inside, h)
        if end is None or not _is_zero(end):
            return None
        rest = f / factor
        main = _decide(rest * (Abs(inside) if isinstance(base, Abs) else inside) ** power, h, 1)
        if not _endless_waves(rest, h) and not _steps(rest):
            return main  # One sign: the two are as good as proportional.
        if power == 1 and main == DIVERGES and _decide(Abs(rest), h, 1) == CONVERGES:
            return DIVERGES
        return None
    return None


def _without_fraction(base):
    """c + k*floor(g) as c + k*g; None when it is not of this form."""
    from solving import Add, Mul, ceiling, floor

    changed = False
    terms = []
    for term in Add.make_args(base):
        factor, step = term.as_independent(floor, ceiling, as_Add=False)
        if isinstance(step, (floor, ceiling)) and factor.is_number:
            term, changed = Mul(factor, step.args[0]), True
        elif term.has(floor, ceiling):
            return None
        terms.append(term)
    return Add(*terms) if changed else None


def beside(local, h):
    """The formula just beside the point: |g| and sign(g) by the sign of g, floor(g) and
    ceil(g) by their value there. What is endless or keeps jumping stays as it is."""
    from solving import Abs, ceiling, floor, sign

    kinds = (Abs, sign, floor, ceiling)
    kept = {}
    for _ in range(12):
        # The innermost first.
        parts = [p for p in local.atoms(*kinds) if p.has(h) and not p.args[0].has(*kinds)]
        if not parts:
            break
        for part in parts:
            replacement = _value_beside(part, h)
            if replacement is None:
                from solving import Dummy

                replacement = Dummy("kept", real=True)
                kept[replacement] = part
            local = local.xreplace({part: replacement})
    for _ in range(12):
        if not any(local.has(mark) for mark in kept):
            break
        local = local.xreplace(kept)
    return local


def _sign_of_waves(part, h):
    """|2 + sin(1/h)| without its bars, sign(2 + sin(1/h)) as 1; None when it changes."""
    from solving import Abs, Integer, sign

    inside = part.args[0]
    if not isinstance(part, (Abs, sign)) or (found := _with_marks(inside, h)) is None:
        return None
    marked, ends = found
    side = _one_sign(marked, ends, h) if _monotonic(marked, ends, h) else None
    if side is None:
        return None
    return Integer(side) if isinstance(part, sign) else side * inside


def _value_by_limit(part, h):
    """sign(g), |g|, floor(g) and ceil(g) from the limit of g. Six samples of ln(1/h) - 60 are
    negative, and yet it is endless."""
    from solving import Abs, Integer, Rational, sign

    inside = part.args[0]
    end = _limit(inside, h)
    if isinstance(part, (Abs, sign)):
        side = None
        if end is not None:
            side = 1 if end.is_extended_positive else -1 if end.is_extended_negative else None
        if side is None:
            side = _sign_near(inside, h)
        if side is None:
            return None
        return Integer(side) if isinstance(part, sign) else side * inside
    if end is None or not _finite(end) or not end.is_real:
        return None
    if end.is_integer is False:
        return part.func(end)
    if end.is_integer:
        side = _sign_near(inside - end, h)
        return None if side is None else part.func(end + Rational(side, 2))
    return None


def _value_beside(part, h):
    from solving import Abs, Integer, sign

    inside = part.args[0]
    if _endless_waves(inside, h):
        # Six equal signs of sin(25/h) are chance. Only bounds prove the sign of a wave.
        return _sign_of_waves(part, h)
    if (proved := _value_by_limit(part, h)) is not None:
        return proved
    values = []
    for distance in ("1e-7", "1.7e-9", "3.1e-12", "1.3e-15", "2.3e-19", "1.1e-24"):
        value = inside.evalf(50, subs={h: distance}, maxn=400)
        if not value.is_real or not value.is_finite:
            return None
        values.append(value)
    if isinstance(part, (Abs, sign)):
        signs = {value.is_positive for value in values}
        if len(signs) != 1 or any(value.is_zero for value in values):
            return None
        positive = signs == {True}
        if isinstance(part, sign):
            return Integer(1 if positive else -1)
        return inside if positive else -inside
    if max(abs(value) for value in values) > 1000:
        return None
    near = {part.func(value) for value in values}
    return near.pop() if len(near) == 1 else None
