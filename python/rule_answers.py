"""The calculator's own rules as one stage of the scheduler, run in an isolated worker.

``antiderivative_rules`` and ``definite_rules`` work on expressions; this
module turns a context into a request and an answer into text, and says in a
sentence which method gave it.
"""

from __future__ import annotations

import math

SECONDS = 5.0

METHODS = {
    "_absolute_logarithms": "log|u| is integrated like log(u), on either side of the zeros of u.",
    "_huge_powers": "Substitute the base of the large power, so that nothing has to be expanded.",
    "_fast_waves": "Product-to-sum identities combine the fast waves into one.",
    "_by_known_derivative": "The integrand is a multiple of the derivative of an inverse function.",
    "_binomials": "Chebyshev's substitution for the root of a binomial.",
    "_undetermined": "The roots and exponentials keep their shape; the remaining coefficients are "
    "solved for and the result is differentiated back.",
    "_hidden_square_root": "The expression under the root is a perfect square.",
    "_fractional_linear": "Substitute t = (x - a)/(x - b), which leaves the root of a binomial in t.",
    "_even_exponentials": "Substitute the exponent, which gives the incomplete gamma function on "
    "either side of its zero.",
    "_inner_exponentials": "Substitute the exponential inside the wave, which leaves sin(t)/t or "
    "cos(t)/t.",
    "_through_inner": "Substitute the inner function u: each term is u' times a power of u, or the "
    "derivative of an inverse function of u.",
    "_products": "Undo the product rule: the coefficients of a sum of products are solved for and "
    "the result is differentiated back.",
    "_by_parts": "Integration by parts, with the inverse function or logarithm differentiated.",
    "_rational_in": "Substitute u = e^x, u = tan(x) or a root of x, which leaves a rational function.",
    "_quadratic_roots": "The root of a quadratic times a polynomial, plus one logarithm or arcsine; "
    "the coefficients are solved for.",
    "_euler": "Euler's substitution: t = sqrt(Q) + sqrt(a)*x or t = (sqrt(Q) - sqrt(c))/x "
    "leaves a rational function.",
    "_quartic_unit": "The continued fraction of the root ends in a constant, so the integral is "
    "one logarithm (Abel).",
    "_denested": "sqrt(a + sqrt(r)) is a sum of two simple roots, as a^2 - r is a square.",
    "_nested_roots": "Take the outermost root as the new variable, which leaves a rational function.",
    "_rewritten": "An identity turns products into sums or clears the roots below the line.",
    "_reciprocal_wave": "Set t = 1/x and evaluate the oscillatory tail by Si, Ci or Fresnel integrals.",
    "_odd": "An odd function on a symmetric interval: the two halves cancel.",
    "_steps": "Split at every step of floor or ceil and add the pieces. An endless sum is added "
    "up to 30 digits and recognised.",
    "_root_of_square": "The expression under the root is a perfect square, so the root is an "
    "absolute value; split where it is 0.",
    "_sums_to_products": "Sums of waves become products, and the common factor cancels.",
    "_whole_periods": "The interval is a whole number of periods: integrate one and multiply.",
    "_shrinking_waves": "The wave repeats, smaller by the same factor each period: integrate one "
    "period and add a geometric series.",
    "_frullani": "Frullani's theorem: the terms are one function f at different scales, so only "
    "f(0) - f(oo) and the logarithms of the scales count.",
    "_full_turn": "Over a full turn every wave cancels, so only the constant term is left.",
    "_waves_over_power": "Write the product as a sum of waves and integrate each over [0, inf).",
    "_whole_line": "Glasser's theorem: over the whole line x - 1/x and the like can be replaced "
    "by one variable.",
    "_arctangent_jumps": "The antiderivative is an arctangent; add pi for each pole of its argument.",
    "_residues": "Residues in the upper half-plane.",
    "_reflection": "Substitute x -> a + b - x and take half of the sum of the two integrals.",
    "_inversion": "Substitute x -> 1/x and take half of the sum of the two integrals.",
    "_even_part": "On a symmetric interval only the even part of the integrand counts.",
    "_pieces": "Split where the absolute value, sign, max or min changes.",
    "_tangent_substitution": "Substitute u = tan(x).",
    "_logarithm_substitution": "Substitute u = log(x).",
    "_beta": "The beta function: x^p*(1 - x^q)^r on [0, 1], or x^p/(1 + x^q)^r on [0, inf).",
    "_shifted_difference": "The integrand is G(x + 1) - G(x), so only the two ends of G count.",
    "_antiderivative": "Find an antiderivative and take its limits at both ends.",
}


def find(func: str, lower: str = "", upper: str = "") -> dict | None:
    """{"form", "number", "rule"} from the rules, with texts, or None."""
    from parser_utils import as_fractions, evaluate_symbolic_function, parse_input_to_solving

    from solving import Float, nsimplify, sstr

    expr = evaluate_symbolic_function(func)
    if expr.has(Float):
        expr = as_fractions(expr)
    if not lower:
        import antiderivative_rules

        found = antiderivative_rules.search(plain_roots(expr))
        return None if found is None else {"form": sstr(found[0]), "number": None, "rule": found[1]}
    import definite_rules

    a, b = (nsimplify(parse_input_to_solving(text), rational=None) for text in (lower, upper))
    if a.has(Float) or b.has(Float):
        a, b = nsimplify(a, rational=True), nsimplify(b, rational=True)
    wave = reciprocal_wave(expr, a, b)
    if wave is not None:
        from symbolic_methods import transformed_number

        form = wave_formula(*wave)
        checked = transformed_number(expr, float(a), float(b))
        if checked and abs(float(form.evalf(25)) - checked[0]) <= 1e-9 * max(1e-6, abs(checked[0])):
            return {"form": sstr(form), "number": float(form.evalf(25)), "rule": "_reciprocal_wave"}
        return None
    form, number, rule = definite_rules.search(expr, a, b)
    if form is None and number is None:
        return None
    if form is not None:
        verdict = definite_rules.agrees(form, expr, a, b)
        number = float(form.evalf(25))
        if verdict is False or (verdict is None and not _plausible(number, func, lower, upper)):
            return None
    return {"form": None if form is None else sstr(form), "number": number, "rule": rule}


def plain_roots(expr):
    """|u|^(1/3)*sign(u) as u^(1/3) again: the rules read odd roots on their real branch."""
    from solving import Abs, Integer, Pow, sign

    signs = {part.args[0] for part in expr.atoms(sign)}

    def root(part):
        inside = part.base.args[0]
        if part.exp.p % 2 == 0:
            return Pow(inside, part.exp)
        return Pow(inside if inside in signs else -inside, part.exp)

    odd = [
        part
        for part in expr.atoms(Pow)
        if isinstance(part.base, Abs) and part.exp.is_Rational and part.exp.q % 2 and part.exp.q > 1
    ]
    needed = {
        side
        for part in odd
        if part.exp.p % 2
        for side in (1, -1)
        if side * part.base.args[0] in signs or (-part.base.args[0]).expand() in signs
    }
    if not odd or (signs and not needed):
        return expr
    changed = expr.xreplace({part: root(part) for part in odd})
    if expr.atoms(Abs) - {part.base for part in odd}:
        return expr
    return changed.xreplace({part: Integer(1) for part in changed.atoms(sign)})


def _plausible(value: float, func: str, lower: str, upper: str) -> bool:
    """False when ordinary quadrature finds a clearly different number.

    It is only a rough check: quadrature can miss a few steps of floor, so
    small differences say nothing, and neither does a failure.
    """
    from parser_utils import parse_input_to_float
    from symbolic_methods import numerical_fallback

    try:
        if not all(math.isfinite(parse_input_to_float(end)) for end in (lower, upper)):
            return True  # Tanh-sinh has just failed there, and it is the better rule.
        number, _error = numerical_fallback(func, lower, upper)
    except Exception:
        return True
    return abs(number - value) <= 1e-2 * max(1e-3, abs(value), abs(number))


def reciprocal_wave(expr, a, b):
    """Match c x^(-p) sin(1/x) and cosine on an interval that touches zero.

    Gives the function, p, where t = 1/x starts, and c, negative when b is the zero."""
    from parser_utils import x_sym

    from solving import S, cos, sin

    if a != 0 and b != 0:
        return None
    end = a if b == 0 else b
    if end.is_negative and end.is_finite:
        # x -> -x. Odd powers only: the others are not real there.
        mirrored = reciprocal_wave(expr.subs(x_sym, -x_sym), -a, -b)
        if mirrored is None or mirrored[1] != 1:
            return None
        wave, power, start, factor = mirrored
        return wave, power, start, -factor
    if not end.is_positive or not end.is_finite:
        return None
    factor, body = expr.as_independent(x_sym, as_Add=False)
    if not (factor.is_real and factor.is_finite):
        return None
    power = -body.as_powers_dict()[x_sym]
    if power not in (1, 3 * S.Half):
        return None
    for wave in (sin, cos):
        if body == wave(1 / x_sym) / x_sym**power:
            return wave, power, 1 / end, factor if a == 0 else -factor
    return None


def wave_formula(wave, power, start, factor):
    from solving import Ci, S, Si, fresnelc, fresnels, pi, sin, sqrt

    if power == 1:
        return factor * (pi / 2 - Si(start) if wave == sin else -Ci(start))
    fresnel = fresnels if wave == sin else fresnelc
    return factor * sqrt(2 * pi) * (S.Half - fresnel(sqrt(2 * start / pi)))


def wanted_first(context: dict) -> bool:
    """Whether the rules should be asked before the engines: floor, huge powers, many periods, ln|u|."""
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving

    from solving import Abs, ceiling, floor, log

    try:
        import antiderivative_rules

        expr = evaluate_symbolic_function(context["resolved_func"])
        if antiderivative_rules.needs_rules_first(expr):
            return True
        if not context["lower"]:
            # No engine integrates these quickly, and none of them has a derivation to show.
            return any(isinstance(part.args[0], Abs) for part in expr.atoms(log))
        if expr.has(floor, ceiling):
            return True
        a, b = (parse_input_to_solving(context[key]) for key in ("lower", "upper"))
        if reciprocal_wave(expr, a, b) is not None:
            return True
        if (b - a).is_finite:
            from integral_analysis import common_period

            period = common_period(expr)
            return period is not None and abs(float((b - a) / period)) > 6
    except Exception:
        return False
    return False


def ask(context: dict, *, timeout: float | None, cancel=None, beside=False) -> dict | None:
    """The rules' answer from a worker process; ``beside`` takes the second one."""
    from integration_engine import CalculationCancelled

    args = (context["resolved_func"], context["lower"], context["upper"])
    try:
        if timeout is None:
            return find(*args)
        from symbolic_service import BESIDE, MAIN

        worker = BESIDE if beside else MAIN
        return worker.run(find, args, min(timeout, SECONDS), cancel)
    except CalculationCancelled:
        raise
    except Exception:
        return None


__all__ = ["METHODS", "ask", "find", "wanted_first"]
