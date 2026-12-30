"""Rationalise powers of one affine expression after direct integration fails."""

from itertools import pairwise
from math import lcm

from parser_utils import x_sym

from solving import (
    Float,
    Integral,
    Piecewise,
    Pow,
    Rational,
    Symbol,
    integrate,
    latex,
    nsimplify,
    simplify,
)


def nested_roots(expr):
    """Whether odd roots stand over a + b*(another root), as in (x^(1/3) - 1)^(1/3).

    SymPy looks at these for seconds and finds nothing, while the substitution for the
    inner root answers at once. With more than that inside, it can take long as well."""

    def roots(part):
        return [
            power
            for power in part.atoms(Pow)
            if power.exp.is_Rational and power.exp.q > 1 and power.base.has(x_sym)
        ]

    outer = [power for power in roots(expr) if roots(power.base)]
    return bool(outer) and all(
        power.exp.q % 2 and _affine_in_a_root(power.base, roots(power.base)) for power in outer
    )


def _affine_in_a_root(base, inner):
    from solving import Abs, sign

    while isinstance(base, Abs):  # The outer root on its real branch.
        base = base.args[0]
    if found := _in_signed_root(base):
        t, replaced = found[:2]
        replaced = replaced.subs(Abs(t) * sign(t), t)
    elif len(inner) == 1 and inner[0].exp.p == 1:
        t = Symbol("t", positive=True)
        replaced = base.xreplace({inner[0]: t})
    else:
        return False
    return not replaced.has(x_sym) and replaced.is_polynomial(t) and replaced.diff(t).is_number


def substitute_roots(expr, limit):
    """Return the answer and a serializable derivation, or None outside this method."""
    if isinstance(limit, tuple) and len(limit) == 3:
        # A typed 0.5 means 1/2; exact limits keep the answer exact.
        limit = (limit[0], *(nsimplify(v, rational=True) for v in limit[1:]))
    signed = signed_root_substitution(expr, limit)
    if signed is not None:
        return signed
    x = x_sym
    bounds = ()
    if isinstance(limit, tuple) and len(limit) == 3 and limit[0] == x:
        bounds = limit[1:]
    elif limit != x:
        return None
    if expr.has(Float, Piecewise):
        return None
    roots = [p for p in expr.atoms(Pow) if p.base.has(x) and p.exp.is_Rational and p.exp.q > 1]
    # In (1 - x**(1/3))**(1/3) only the inner root is affine.
    linear = [p for p in roots if p.base.is_polynomial(x) and not p.base.diff(x).has(x)]
    if not linear or len({p.base for p in linear}) != 1:
        return None
    base = linear[0].base
    if any(p not in linear and not p.base.has(*linear) for p in roots):
        return None
    a, b = base.diff(x), base.subs(x, 0)
    if not a.is_real or not a.is_nonzero or not b.is_real:
        return None
    degree = lcm(*(p.exp.q for p in linear))
    if degree > 24:
        return None
    endpoints = [base.subs(x, end) for end in bounds]
    if any(v.is_nonnegative is not True or v.is_finite is not True for v in endpoints):
        return None
    t = Symbol("t", positive=True)
    inverse = (t**degree - b) / a
    jac = inverse.diff(t)
    replaced = expr.xreplace({p: t ** (degree * p.exp) for p in linear})
    transformed = replaced.subs(x, inverse) * jac
    if transformed.has(x) or transformed == expr.subs(x, t):
        return None
    root = Rational(1, degree)
    limits = (t, *(v**root for v in endpoints)) if bounds else t
    value = integrate(transformed, limits)
    if value.has(Integral, Piecewise, Float):
        return None
    if bounds:
        if value.is_real is not True or value.is_finite is not True:
            return None
        answer = value
    else:
        answer = value.subs(t, base**root)
        if simplify(answer.diff(x) - expr) != 0:
            return None
    # A second affine change can expose a sum of ordinary powers. Show
    # the terms when their individual integrals verify the returned value.
    expansion = None
    if bounds and limits[1:] == (0, 1) and transformed.has(1 - t):
        u = Symbol("u", positive=True)
        expanded = transformed.subs(t, 1 - u).expand()
        terms = expanded.as_ordered_terms()
        if 1 < len(terms) <= 5:
            parts = [term.as_coeff_exponent(u) for term in terms]
            if all(not c.has(u) and n.is_Rational and n > -1 for c, n in parts):
                totals = [c / (n + 1) for c, n in parts]
                if sum(totals) == answer:
                    expansion = {
                        "change": rf"u=1-t,\quad {latex(Integral(expanded, (u, 0, 1)))}",
                        "terms": " + ".join(latex(v) for v in totals).replace("+ -", "-"),
                        "text": f"Substitute u = 1 - t. Integrate {expanded} from 0 to 1.",
                    }
    return answer, {
        "expansion": expansion,
        "change": rf"x={latex(inverse)},\quad dx={latex(jac)}\,dt",
        "integral": latex(Integral(transformed, limits)),
        "value": latex(value),
        "text": f"Substitute x = {inverse}, dx = ({jac}) dt.\n{Integral(transformed, limits)} = {value}",
    }


def _in_signed_root(expr):
    """``(t, expression in t, x in t, base, degree)`` for the real odd roots of one affine
    base, written |u|^(p/q) and sign(u), with t^degree = u; or None."""
    from solving import Abs, sign

    roots = [
        p
        for p in expr.atoms(Pow)
        if p.exp.is_Rational and p.exp.q % 2 == 1 and p.exp.q > 1 and p.base.has(x_sym)
    ]

    def root_base(p):
        return p.base.args[0] if p.base.func is Abs else p.base

    linear = [
        p
        for p in roots
        if root_base(p).is_polynomial(x_sym) and not root_base(p).diff(x_sym).has(x_sym)
    ]
    if not linear or len({root_base(p) for p in linear}) != 1:
        return None
    base = root_base(linear[0])
    a, b = base.diff(x_sym), base.subs(x_sym, 0)
    degree = lcm(*(p.exp.q for p in linear))
    if degree > 24 or not a.is_real or not a.is_nonzero or not b.is_real:
        return None
    if not expr.has(Abs, sign):
        return None
    t = Symbol("t", real=True)
    inverse = (t**degree - b) / a
    replaced = expr.xreplace(
        {p: (Abs(t) if p.base.func is Abs else t) ** (degree * p.exp) for p in linear}
    )
    replaced = replaced.xreplace({sign(base): sign(t)})
    return t, replaced.subs(x_sym, inverse), inverse, base, degree


def signed_root_zeros(expr) -> list:
    """The real zeros of an expression such as |x|^(1/3)*sign(x) - 1, which no solver
    finds in this form; [] when it is of another kind."""
    from solving import Abs, real_roots, sign

    found = _in_signed_root(expr)
    if found is None:
        return []
    t, replaced, inverse, _base, _degree = found
    replaced = replaced.subs(Abs(t) * sign(t), t)
    if not replaced.is_polynomial(t) or not replaced.has(t):
        return []
    return [inverse.subs(t, zero) for zero in set(real_roots(replaced, t))]


def signed_root_substitution(expr, limit):
    """Rationalise real odd roots across a finite interval, splitting at sign changes."""
    from solving import Abs, FiniteSet, Interval, S, real_root, sign, solveset

    if not isinstance(limit, tuple) or len(limit) != 3 or limit[0] != x_sym:
        return None
    lower, upper = (S(v) for v in limit[1:])
    if not all(v.is_real and v.is_finite for v in (lower, upper)):
        return None
    found = _in_signed_root(expr)
    if found is None:
        return None
    t, replaced, inverse, base, degree = found
    transformed = replaced * inverse.diff(t)
    # For odd n, |t|**n sign(t) is t**n, including t=0.
    transformed = transformed.replace(
        lambda node: node.is_Mul and node.has(sign(t)),
        lambda node: node.subs(Abs(t) * sign(t), t),
    )
    lo, hi = [real_root(base.subs(x_sym, end), degree) for end in (lower, upper)]
    orientation = 1 if lo <= hi else -1
    lo, hi = sorted((lo, hi))
    points = {lo, hi}
    signed = transformed.atoms(Abs, sign)
    for node in signed:
        polynomial = node.args[0]
        if not polynomial.is_polynomial(t):
            return None
        zeros = solveset(polynomial, t, domain=Interval(lo, hi))
        if zeros is S.EmptySet:
            continue
        if not isinstance(zeros, FiniteSet):
            return None
        points.update(zeros)
    points = sorted(points)
    terms = []
    for left, right in pairwise(points):
        middle = (left + right) / 2
        replacements = {}
        for node in signed:
            base_value = node.args[0]
            direction = sign(base_value.subs(t, middle))
            if direction not in (-1, 0, 1):
                return None
            replacements[node] = direction * base_value if node.func is Abs else direction
        integrand = transformed.xreplace(replacements)
        affine = [
            power.base
            for power in integrand.atoms(Pow)
            if power.exp.is_Rational
            and power.exp.q > 1
            and power.base.is_polynomial(t)
            and power.base.diff(t).is_number
        ]
        if len(set(affine)) == 1:
            base = affine[0]
            slope = base.diff(t)
            u = Symbol("u", positive=True)
            mapped = integrand.subs(t, (u - base.subs(t, 0)) / slope).expand() / slope
            value = integrate(mapped, (u, base.subs(t, left), base.subs(t, right)))
        else:
            value = integrate(integrand, (t, left, right))
        if (
            value.has(Integral, Piecewise, Float)
            or value.is_real is not True
            or value.is_finite is not True
        ):
            return None
        terms.append((integrand, left, right, value))
    answer = simplify(orientation * sum(item[3] for item in terms))
    formula = " + ".join(latex(Integral(f, (t, left, right))) for f, left, right, _ in terms)
    if orientation < 0:
        formula = r"-\left(" + formula + r"\right)"
    return answer, {
        "expansion": None,
        "change": rf"x={latex(inverse)},\quad dx={latex(inverse.diff(t))}\,dt",
        "integral": formula,
        "value": latex(answer),
        "text": f"Substitute x = {inverse}. Split at real branch boundaries. {formula} = {answer}",
    }
