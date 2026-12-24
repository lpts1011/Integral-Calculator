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
    return None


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

    mpmath = own_precision.context(25)

    denominator = math.lcm(*(int(ratio.q) for ratio in ratios))
    try:
        function = own_precision.function(u, w, 25)
        period = mpmath.mpf(denominator) * (1 if steps else 2 * mpmath.pi)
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
    return abs(mean) > 1e-6 * size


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


def _value_beside(part, h):
    from solving import Abs, Integer, sign

    inside = part.args[0]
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
