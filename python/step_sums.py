"""Integrals of floor in one step, without listing its jumps.

- A sum of floors of straight lines, however many jumps there are: with n = floor(u) the
  integral of floor(u) from 0 to u is n(n - 1)/2 + n(u - n).
- Powers of x times floor(1/x^q) on [0, 1], or floor(x^q) on [1, inf): floor(1/x^q) counts the
  n with x <= n^(-1/q), so x^p floor(1/x^q) gives zeta((p + 1)/q)/(p + 1). With the powers
  that make a difference converge, as in 1/x - floor(1/x), the same formula holds with the
  zeta function's continuation: the integral of {u} u^(-s - 1) over [1, inf) is
  1/(s - 1) - zeta(s)/s for s > 0, and with {u} - 1/2 in place of {u} for s > -1.
"""

from __future__ import annotations


def straight_floors(expr, a, b, integrate):
    """The integral of c0(x) + c1*floor(k*x + d) + ..., or None. ``integrate`` does c0."""
    from parser_utils import x_sym

    from solving import Add, Integer, ceiling, floor

    if not (a.is_finite and b.is_finite) or not expr.has(floor, ceiling):
        return None
    total, rest = Integer(0), []
    for term in Add.make_args(expr.expand()):
        factor, step = term.as_independent(floor, ceiling, as_Add=False)
        if step == 1:
            rest.append(term)
            continue
        if factor.has(x_sym) or not isinstance(step, (floor, ceiling)):
            return None
        inside = step.args[0]
        slope = inside.diff(x_sym)
        if not slope.is_number or not slope.is_real or slope == 0 or inside.has(floor, ceiling):
            return None
        # ceil(u) = -floor(-u)
        way = 1 if isinstance(step, floor) else -1
        ends = [_floor_area(way * inside.subs(x_sym, end)) for end in (b, a)]
        total += factor * (ends[0] - ends[1]) / slope
    if not rest:
        return total
    smooth = integrate(Add(*rest), a, b)
    return None if smooth is None else total + smooth


def _floor_area(u):
    from solving import floor

    n = floor(u)
    return n * (n - 1) / 2 + n * (u - n)


def powers_and_floors(expr, a, b):
    """The integral of a sum of a*x^p and b*x^p*floor(x^(-q)) on [0, 1], or None."""
    from parser_utils import x_sym

    from solving import Integer, oo, powdenest

    if a == 1 and b == oo:
        # x = 1/t, dx = dt/t^2
        positive = _positive()
        turned = powdenest(expr.subs(x_sym, 1 / positive) / positive**2, force=True)
    elif a == 0 and b == 1:
        positive = _positive()
        turned = expr.subs(x_sym, positive)
    else:
        return None
    found = _terms(turned, positive)
    if found is None:
        return None
    plain, stepped, q = found
    if not stepped:
        return None
    # floor(u) = (u - 1/2) - ({u} - 1/2). The powers that are left have to be integrable at
    # 0, and the areas of the last part, which swings around 0, have to shrink.
    net = dict(plain)
    for p, factor in stepped.items():
        net[p - q] = net.get(p - q, Integer(0)) + factor
        net[p] = net.get(p, Integer(0)) - factor / 2
    if any(factor != 0 and p <= -1 for p, factor in net.items()):
        return None
    if any(p + 1 <= -q or p == -1 for p in stepped):
        return None
    return _with_zeta(plain, stepped, q)


def _positive():
    from solving import Dummy

    return Dummy("t", positive=True)


def _terms(expr, t):
    """({p: a}, {p: b}, q) for the powers and the powers times floor(t^-q), or None."""
    from solving import Add, Integer, floor

    plain, stepped, q = {}, {}, None
    for term in Add.make_args(expr.expand()):
        factor, moving = term.as_independent(t, as_Add=False)
        step, power = Integer(1), Integer(0)
        for part in moving.as_ordered_factors():
            base, exponent = part.as_base_exp()
            if isinstance(part, floor):
                if step != 1:
                    return None
                step = part
            elif base == t and exponent.is_Rational:
                power += exponent
            elif part == 1:
                continue
            else:
                return None
        if step == 1:
            plain[power] = plain.get(power, Integer(0)) + factor
            continue
        base, exponent = step.args[0].as_base_exp()
        if base != t or not exponent.is_Rational or not exponent < 0 or q not in (None, -exponent):
            return None
        q = -exponent
        stepped[power] = stepped.get(power, Integer(0)) + factor
    return plain, stepped, q


def _with_zeta(plain, stepped, q):
    from solving import EulerGamma, Integer, zeta

    total, plain = Integer(0), dict(plain)
    for p, factor in stepped.items():
        s = (p + 1) / q
        if s == 1:
            # Together with -factor/x, whose pole cancels that of the zeta function.
            total += factor * (EulerGamma - 1) / q
            plain[p - q] = plain.get(p - q, Integer(0)) + factor
        else:
            total += factor * zeta(s) / (p + 1)
    return total + sum(factor / (p + 1) for p, factor in plain.items() if factor != 0)


__all__ = ["powers_and_floors", "straight_floors"]
