"""Rationalise powers of one affine expression after direct integration fails."""

from math import lcm

from parser_utils import x_sym

from solving import Float, Integral, Piecewise, Pow, Rational, Symbol, integrate, latex, simplify


def substitute_roots(expr, limit):
    """Return the answer and a serializable derivation, or None outside this method."""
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
