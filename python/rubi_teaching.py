"""Textbook reductions from Rubi's rule families, expressed as Solving rule trees.

Rule index: https://rulebasedintegration.org/integrationRules.html
The patterns and guards here are a Python implementation of the mathematical
identities, not an interpreter for Mathematica rules.
"""

from dataclasses import dataclass

from solving import (
    Add,
    Dummy,
    Integral,
    Mul,
    S,
    apart,
    cos,
    cosh,
    cot,
    csc,
    exp,
    log,
    sec,
    sin,
    sinh,
    tan,
)
from solving.integrals.manualintegrate import (
    AddRule,
    ConstantTimesRule,
    PartsRule,
    RewriteRule,
    Rule,
    URule,
    integral_steps,
)
from solving.simplify.fu import TR8

# Keep the resulting derivations short enough to display in the calculator.
_MAX_POWER = 12


@dataclass
class RubiRewrite(RewriteRule):
    title: str


@dataclass
class RubiSubstitution(URule):
    title: str


@dataclass
class RubiReduction(Rule):
    integrand: object
    variable: object
    boundary_term: object
    multiplier: object
    tail: Rule | None
    title: str

    def eval(self):
        return self.boundary_term + (self.multiplier * self.tail.eval() if self.tail else 0)

    def contains_dont_know(self):
        return self.tail is not None and self.tail.contains_dont_know()

    def formula(self):
        if self.tail is None:
            return self.boundary_term
        return self.boundary_term + self.multiplier * Integral(self.tail.integrand, self.variable)


def _affine_slope(expr, x):
    slope = expr.diff(x)
    if slope.is_real is True and slope.is_zero is False and not slope.has(x):
        return slope
    return None


def _power_factors(expr):
    return (factor.as_base_exp() for factor in Mul.make_args(expr))


def _binomial(expr, x, build):
    """Rubi 1.1.1 and 1.1.3.2: substitute the affine or binomial base."""
    u = Dummy("u")
    for base, power in _power_factors(expr):
        if not base.is_Add or not power.is_Rational or power.is_Integer or not base.has(x):
            continue
        rest = expr / base**power
        slope = _affine_slope(base, x)
        if slope is not None and rest.is_polynomial(x):
            degree = rest.as_poly(x).degree()
            if not 1 <= degree <= _MAX_POWER:
                continue
            mapped = (rest.subs(x, (u - base.subs(x, 0)) / slope) / slope).expand()
        else:
            constant, dependent = base.as_independent(x, as_Add=True)
            scale, monomial = dependent.as_independent(x, as_Add=False)
            variable, degree = monomial.as_base_exp()
            m = rest.as_powers_dict().get(x, S.Zero)
            if variable != x or not degree.is_Integer or degree <= 1 or not m.is_Integer:
                continue
            coefficient = rest / x**m
            ratio = (m + 1) / degree
            if coefficient.has(x) or not ratio.is_Integer or not 1 <= ratio <= _MAX_POWER:
                continue
            mapped = (
                coefficient * ((u - constant) / scale) ** (ratio - 1) / (scale * degree)
            ).expand()
        integrand = (mapped * u**power).expand()
        return RubiSubstitution(expr, x, u, base, build(integrand, u), "step_rubi_binomial")
    return None


def _trig_powers(expr, x, build):
    """Rubi 4.3–4.6: reduce integer powers or reserve a derivative factor."""
    pairs = {tan: sec, cot: csc, sec: tan, csc: cot}
    for base, n in _power_factors(expr):
        if base.func not in pairs or not n.is_Integer or not 1 <= n <= _MAX_POWER:
            continue
        angle = base.args[0]
        slope = _affine_slope(angle, x)
        if slope is None:
            continue
        complement = pairs[base.func](angle)
        direction = -1 if base.func in (cot, csc) else 1
        if base.func in (sec, csc):
            m = expr.as_powers_dict().get(complement, S.Zero)
            if m.is_Integer and 1 <= m <= _MAX_POWER and expr == base**n * complement**m:
                u = Dummy("u")
                if n >= 2 and n % 2 == 0:
                    # Reserve sec² or csc² as the derivative of tan or cot.
                    rest = u**m * (1 + u**2) ** ((n - 2) / 2) * direction / slope
                    return RubiSubstitution(
                        expr,
                        x,
                        u,
                        complement,
                        build(rest.expand(), u),
                        "step_rubi_trig_substitution",
                    )
                if m % 2 == 1:
                    # Reserve sec*tan or csc*cot as the derivative of sec or csc.
                    rest = u ** (n - 1) * (u**2 - 1) ** ((m - 1) / 2) * direction / slope
                    return RubiSubstitution(
                        expr,
                        x,
                        u,
                        base,
                        build(rest.expand(), u),
                        "step_rubi_trig_substitution",
                    )
                if m % 2 == 0:
                    rewritten = (base**n * (base**2 - 1) ** (m / 2)).expand()
                    return RubiRewrite(
                        expr,
                        x,
                        rewritten,
                        build(rewritten, x),
                        "step_rubi_trig_identity",
                    )
        if expr != base**n or n < 2:
            continue
        if base.func in (tan, cot):
            return RubiReduction(
                expr,
                x,
                direction * base ** (n - 1) / (slope * (n - 1)),
                -1,
                build(base ** (n - 2), x),
                "step_rubi_reduce_trig",
            )
        return RubiReduction(
            expr,
            x,
            direction * base ** (n - 2) * complement / (slope * (n - 1)),
            (n - 2) / (n - 1),
            None if n == 2 else build(base ** (n - 2), x),
            "step_rubi_reduce_trig",
        )
    return None


def _sine_cosine(expr, x, build):
    """Rubi 4.1, 4.2 and 4.7.4: reserve a derivative or use product-to-sum."""
    factors = tuple(_power_factors(expr))
    if not factors or not all(
        base.func in (sin, cos)
        and n.is_Integer
        and 1 <= n <= _MAX_POWER
        and _affine_slope(base.args[0], x) is not None
        for base, n in factors
    ):
        return None
    total_power = sum(n for _, n in factors)
    if total_power < 2:
        return None
    if len(factors) <= 2 and len({base.args[0] for base, _ in factors}) == 1:
        argument = factors[0][0].args[0]
        for base, n in factors:
            if n % 2:
                u = Dummy("u")
                other = cos(argument) if base.func == sin else sin(argument)
                orientation = -1 if base.func == sin else 1
                exponent = expr.as_powers_dict().get(other, S.Zero)
                rest = (
                    orientation
                    * u**exponent
                    * (1 - u**2) ** ((n - 1) / 2)
                    / _affine_slope(argument, x)
                )
                return RubiSubstitution(
                    expr,
                    x,
                    u,
                    other,
                    build(rest.expand(), u),
                    "step_rubi_trig_substitution",
                )
    if total_power > _MAX_POWER:
        return None
    rewritten = TR8(expr).expand()
    if rewritten != expr and len(Add.make_args(rewritten)) <= 24:
        return RubiRewrite(expr, x, rewritten, build(rewritten, x), "step_rubi_product_to_sum")
    return None


def _quadratic_denominator(expr, x, build):
    """Reduce repeated quadratic factors after polynomial division/partial fractions."""
    for base, power in _power_factors(expr):
        if not power.is_Integer or not -_MAX_POWER <= power <= -2 or not base.is_polynomial(x):
            continue
        poly = base.as_poly(x)
        if poly.degree() != 2:
            continue
        numerator = (expr / base**power).cancel()
        if not numerator.is_polynomial(x) or numerator.as_poly(x).degree() > 1:
            continue
        a, b, c = poly.all_coeffs()
        offset = c - b**2 / (4 * a)
        if offset.is_zero is not False or not all(v.is_real is True for v in (a, b, c)):
            continue
        n = -power
        shift = x + b / (2 * a)
        # Separate the numerator's derivative term before reducing 1/Q**n.
        derivative_factor = numerator.diff(x) / (2 * a)
        constant = (numerator - derivative_factor * base.diff(x)).expand()
        boundary = -derivative_factor / ((n - 1) * base ** (n - 1))
        boundary += constant * shift / (2 * offset * (n - 1) * base ** (n - 1))
        return RubiReduction(
            expr,
            x,
            boundary,
            constant * (2 * n - 3) / (2 * offset * (n - 1)),
            build(1 / base ** (n - 1), x) if constant else None,
            "step_rubi_reduce_quadratic",
        )
    return None


def _log_powers(expr, x, build):
    """Reduce powers of log(ax+b) multiplied by a power of its argument."""
    for logarithm, n in _power_factors(expr):
        if logarithm.func != log or not n.is_Integer or not 1 <= n <= _MAX_POWER:
            continue
        argument = logarithm.args[0]
        slope = _affine_slope(argument, x)
        if slope is None:
            continue
        rest = expr / logarithm**n
        _, m = rest.as_base_exp()
        if rest == 1:
            m = S.Zero
        elif rest.as_base_exp()[0] != argument or not m.is_Rational:
            continue
        if m == -1:
            u = Dummy("u")
            return RubiSubstitution(
                expr, x, u, logarithm, build(u**n / slope, u), "step_rubi_log_substitution"
            )
        return RubiReduction(
            expr,
            x,
            argument ** (m + 1) * logarithm**n / (slope * (m + 1)),
            -n / (m + 1),
            build(argument**m * logarithm ** (n - 1), x),
            "step_rubi_reduce_log",
        )
    return None


def _polynomial_parts(expr, x, build):
    """Reduce a polynomial factor by parts against a linear exp/trig/hyperbolic function."""
    factors = Mul.make_args(expr)
    for func in factors:
        if func.func not in (exp, sin, cos, sinh, cosh) or _affine_slope(func.args[0], x) is None:
            continue
        polynomial = Mul(*(factor for factor in factors if factor != func))
        if not polynomial.is_polynomial(x) or not 1 <= polynomial.as_poly(x).degree() <= _MAX_POWER:
            continue
        first = integral_steps(func, x)
        primitive = first.eval()
        if not primitive.has(Integral):
            return PartsRule(
                expr, x, polynomial, func, first, build(polynomial.diff(x) * primitive, x)
            )
    return None


def rubi_rule(expr, x, depth=0):
    """Build a tree using the ported rules, with existing rules for the leaves."""
    if depth >= 15 or expr.count_ops() > 80:
        return None

    def build(child, variable):
        return rubi_rule(child, variable, depth + 1) or integral_steps(child, variable)

    constant, dependent = expr.as_independent(x, as_Add=False)
    if dependent == 1:
        return None
    if constant != 1:
        step = rubi_rule(dependent, x, depth + 1)
        return ConstantTimesRule(expr, x, constant, dependent, step) if step is not None else None
    if expr.is_Add:
        children = [(term, rubi_rule(term, x, depth + 1)) for term in expr.args]
        if any(step is not None for _, step in children):
            return AddRule(expr, x, [step or integral_steps(term, x) for term, step in children])
        return None
    for family in (
        _binomial,
        _trig_powers,
        _sine_cosine,
        _quadratic_denominator,
        _log_powers,
        _polynomial_parts,
    ):
        if step := family(expr, x, build):
            return step
    numerator, denominator = expr.as_numer_denom()
    if (
        denominator.has(x)
        and numerator.is_polynomial(x)
        and denominator.is_polynomial(x)
        and denominator.as_poly(x).degree() <= _MAX_POWER
    ):
        rewritten = apart(expr, x)
        if rewritten.is_Add and rewritten != expr:
            substep = build(rewritten, x)
            return RubiRewrite(expr, x, rewritten, substep, "step_partial_fractions")
    return None
