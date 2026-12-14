"""Real rational powers for definite integrals and real-valued input fields."""

from __future__ import annotations

from solving import Abs, I, Pow, sign
from solving.abc import x as x_sym
from solving.calculus.accumulationbounds import AccumBounds


def _odd_power(node):
    if not isinstance(node, Pow):
        return False
    exp = node.exp
    return exp.is_Rational and exp.q > 1 and exp.q % 2 == 1


def _base_sign(base, interval):
    """Return 1 or -1 for a one-sided range, and 0 when a sign change is possible."""
    if base.func is Abs or base.is_nonnegative:
        return 1
    if base.is_nonpositive:
        return -1
    if interval is None:
        return 0
    try:
        bounds = base.subs(x_sym, interval)
        if isinstance(bounds, AccumBounds):
            if bounds.min.is_extended_nonnegative:
                return 1
            if bounds.max.is_extended_nonpositive:
                return -1
    except (ArithmeticError, TypeError, ValueError, NotImplementedError):
        # Some functions have no interval arithmetic implementation.
        pass
    return 0


def real_odd_roots(expr, lower=None, upper=None):
    """Use the reduced denominator to choose the real branch of each odd root.

    Keep one-sided bases simple for symbolic integration. When the sign is
    uncertain, evaluate it at the actual argument, including between quadrature
    nodes and arbitrarily far out on an unbounded interval.
    """
    if not any(_odd_power(power) for power in expr.atoms(Pow)):
        return expr
    interval = None
    if lower is not None and upper is not None:
        lo, hi = sorted((lower, upper))
        interval = AccumBounds(lo, hi)

    def rewrite(power):
        return _real_power(power.base, power.exp, interval)

    # Replace from the inside out so an outer root sees its real-valued base.
    return expr.replace(_odd_power, rewrite)


def _real_power(base, exp, interval):
    if not exp.is_Rational or exp.q % 2 == 0 or exp.q == 1:
        return Pow(base, exp)
    if base.has(I) or base.is_extended_real is False:
        return Pow(base, exp)
    direction = _base_sign(base, interval)
    if direction == 1:
        return Pow(base, exp)
    magnitude = (-base if direction == -1 else Abs(base)) ** abs(exp)
    if exp.p % 2:
        magnitude *= -1 if direction == -1 else sign(base)
    return 1 / magnitude if exp.p < 0 else magnitude


def _check_even_domain(base, bounds):
    """Only cancel an even root when its real domain covers the interval."""
    from solving import Dummy

    if base.subs(x_sym, Dummy(real=True)).is_nonnegative:
        return
    if bounds:
        # Prove nonnegativity locally when the same x occurs several times.
        pending = [(*sorted(bounds), 0)]
        while pending:
            lo, hi, depth = pending.pop()
            if _base_sign(base, AccumBounds(lo, hi)) == 1:
                continue
            if lo == hi and base.subs(x_sym, lo).is_nonnegative:
                continue
            if depth == 5 or not (lo.is_finite and hi.is_finite):
                break
            mid = (lo + hi) / 2
            if base.subs(x_sym, mid).is_negative:
                break
            pending.extend([(lo, mid, depth + 1), (mid, hi, depth + 1)])
        else:
            return
    raise ValueError("Cannot verify a nonnegative base for a nested even root.")


def nested_real_expression(text, symbols, substitutions, bounds):
    """Resolve real powers before automatic evaluation can flatten their bases.

    Re-evaluating the simplified tree cannot distinguish sqrt(x**(2/3))
    from x**(1/3). Keep the input tree until the inner signs are known.
    Return None for the ordinary parser when no nested powers need handling.
    """
    if text.count("^") + text.count("**") + text.count("sqrt") < 2:
        return None
    from parser_utils import PARSER_TRANSFORMATIONS, SAFE_GLOBALS

    from solving import Add, Mul, Piecewise
    from solving.parsing.solving_parser import parse_expr

    try:
        expr = parse_expr(
            text,
            local_dict=dict(symbols),
            global_dict=dict(SAFE_GLOBALS, Add=Add, Mul=Mul, Pow=Pow),
            transformations=PARSER_TRANSFORMATIONS,
            evaluate=False,
        )
    except (TypeError, ValueError, NameError, AttributeError, SyntaxError):
        return None
    if expr.has(Piecewise, I) or not any(p.base.has(Pow) for p in expr.atoms(Pow)):
        return None
    interval = AccumBounds(*sorted(bounds)) if bounds else None
    changed = False

    def visit(node, inside=False, outer=None):
        nonlocal changed
        if not node.args:
            return substitutions.get(node, node)
        if not isinstance(node, Pow):
            return node.func(*(visit(arg, inside) for arg in node.args))
        exp = visit(node.exp)
        base = visit(node.base, True, exp)
        if inside and exp.is_Rational and exp.q > 1:
            changed = True
            # Do not cancel an undefined even root.
            if exp.q % 2 == 0 and outer is not None and outer.is_Rational:
                combined = exp * outer
                if (
                    combined.q % 2
                    and _base_sign(base, interval) != 1
                    and (not base.free_symbols or bounds)
                ):
                    _check_even_domain(base, bounds)
        return _real_power(base, exp, interval)

    result = visit(expr)
    return result if changed else None
