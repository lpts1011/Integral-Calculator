"""Write a parsed formula as JavaScript, exactly as it stands.

Nothing is simplified, so sqrt(x)^2 stays undefined below 0. The code uses x for
the variable, U for what other lines define and S for web/js/special.js. In an
equation it uses y as well.
"""

from __future__ import annotations

from derivatives import is_mark

from solving import S as Constants
from solving.core import Add, Mul, Pow
from solving.core.function import AppliedUndef
from solving.core.relational import Relational
from solving.logic.boolalg import And, Not, Or

SIMPLE = {
    "sin": "Math.sin",
    "cos": "Math.cos",
    "tan": "Math.tan",
    "asin": "Math.asin",
    "acos": "Math.acos",
    "atan": "Math.atan",
    "sinh": "Math.sinh",
    "cosh": "Math.cosh",
    "tanh": "Math.tanh",
    "asinh": "Math.asinh",
    "acosh": "Math.acosh",
    "atanh": "Math.atanh",
    "exp": "Math.exp",
    "Abs": "Math.abs",
    "sign": "Math.sign",
    "floor": "Math.floor",
    "ceiling": "Math.ceil",
    "Min": "Math.min",
    "Max": "Math.max",
    "gamma": "S.gamma",
    "zeta": "S.zeta",
    "erf": "S.erf",
    "erfc": "S.erfc",
}
# A power above this can overflow within the range of an ordinary graph.
LARGE = 20
# 1/f(x), and f(1/x).
RECIPROCAL = {
    "sec": "cos",
    "csc": "sin",
    "cot": "tan",
    "sech": "cosh",
    "csch": "sinh",
    "coth": "tanh",
}
OF_RECIPROCAL = {"asec": "acos", "acsc": "asin", "acot": "atan", "acoth": "atanh"}


class NotDrawable(ValueError):
    """The formula has a part that has no real value to draw."""


def _number(expr) -> str:
    if expr is Constants.Pi:
        return "Math.PI"
    if expr is Constants.Exp1:
        return "Math.E"
    if expr is Constants.Infinity:
        return "Infinity"
    if expr is Constants.NegativeInfinity:
        return "(-Infinity)"
    if expr is Constants.NaN or expr is Constants.ComplexInfinity:
        return "NaN"
    if expr.is_Rational and not expr.is_Integer:
        return f"({float(expr.p)!r}/{float(expr.q)!r})"
    try:
        value = float(expr)
    except (TypeError, OverflowError) as error:
        raise NotDrawable("This formula uses a number that is too large or not real.") from error
    if value in (float("inf"), float("-inf")):
        return "Infinity" if value > 0 else "(-Infinity)"
    text = repr(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)
    return f"({text})" if value < 0 else text


def _constant(expr):
    """The exponent as one number when it has no letters, such as 1/3 for 1*3**(-1)."""
    if expr.is_Number or expr.free_symbols or expr.atoms(AppliedUndef):
        return expr
    return expr.doit()


def _power(base, exponent, to) -> str:
    exponent = _constant(exponent)
    if base is Constants.Exp1:
        return f"Math.exp({to(exponent)})"
    if exponent == -1:
        return f"(1/{to(base)})"
    if exponent == Constants.Half:
        return f"Math.sqrt({to(base)})"
    if exponent.is_Integer:
        return f"Math.pow({to(base)}, {to(exponent)})"
    return f"S.pow({to(base)}, {to(exponent)})"


def _product(expr, to) -> str:
    above, below = [], []
    for factor in expr.args:
        # Dividing once is more exact than multiplying by 1/49.
        if isinstance(factor, Pow) and _constant(factor.exp) == -1:
            below.append(to(factor.base))
        else:
            above.append(to(factor))
    text = "*".join(above) or "1"
    return f"({text}/({'*'.join(below)}))" if below else f"({text})"


def _condition(condition, to) -> str:
    if condition is Constants.true:
        return "true"
    if condition is Constants.false:
        return "false"
    if isinstance(condition, (And, Or)):
        sign = " && " if isinstance(condition, And) else " || "
        return "(" + sign.join(_condition(part, to) for part in condition.args) + ")"
    if isinstance(condition, Not):
        return f"(!{_condition(condition.args[0], to)})"
    if isinstance(condition, Relational):
        return f"({to(condition.lhs)} {condition.rel_op} {to(condition.rhs)})"
    raise NotDrawable("This condition cannot be drawn.")


def _can_overflow(expr) -> bool:
    """Whether a part may be too large although the whole is not."""
    if not expr.args or expr.is_Pow is False and not isinstance(expr, (Add, Mul)):
        return False
    for node in _nodes(expr):
        if node.func.__name__ in {"exp", "gamma"}:
            return True
        if isinstance(node, Pow):
            exponent = _constant(node.exp)
            if not exponent.is_number or abs(exponent) > LARGE:
                return True
    return False


def _nodes(expr):
    waiting = [expr]
    while waiting:
        node = waiting.pop()
        yield node
        waiting.extend(node.args)


def _wide(expr, to) -> str:
    """The same formula with numbers of unlimited size (see special.js)."""

    def wide(node) -> str:
        if isinstance(node, (Add, Mul)):
            name = "wideAdd" if isinstance(node, Add) else "wideMul"
            return f"S.{name}({', '.join(wide(part) for part in node.args)})"
        if isinstance(node, Pow):
            if node.base is Constants.Exp1:
                return f"S.wideExp({to(node.exp)})"
            return f"S.widePow({wide(node.base)}, {to(_constant(node.exp))})"
        if node.func.__name__ == "exp":
            return f"S.wideExp({to(node.args[0])})"
        return f"S.wide({to(node)})"

    return wide(expr)


def to_js(expr, variable: str | None, *, plane: bool = False, slope=None) -> str:
    """JavaScript for ``expr``; ``variable`` is the name of the letter drawn along x.

    With ``plane`` the letter y is the height, as in an equation. ``slope`` turns a
    derivative in the formula into a derivatives.Slope."""
    names = {variable: "x"}
    if plane:
        names["y"] = "y"
    return _written(expr, names, slope)


def _written(expr, names: dict, slope) -> str:
    def derivative(node) -> str:
        """S.slope(where, formula, what must have a value there, where to be careful)."""
        found = slope(node)
        # Its own letter, because one derivative can stand inside another.
        letter = f"v{len(names)}"
        inside = {**names, found.variable.name: letter}

        def write(part) -> str:
            return _written(part, inside, slope)

        parts = ", ".join(f"({letter}) => {write(p)}" for p in (found.function, *found.lower))
        careful = ", ".join(write(part) for part in found.careful)
        return (
            f"S.slope({_written(found.at, names, slope)}, ({letter}) => {write(found.value)}, "
            f"[{parts}], ({letter}) => [{careful}])"
        )

    def to(node) -> str:
        if node.is_Symbol:
            return names.get(node.name) or f"U.{node.name}"
        if node is Constants.ImaginaryUnit:
            raise NotDrawable("Complex numbers cannot be drawn.")
        if node.is_number and not node.args:
            return _number(node)
        if isinstance(node, Add):
            return "(" + " + ".join(to(part) for part in node.args) + ")"
        if isinstance(node, Mul):
            return _product(node, to)
        if isinstance(node, Pow):
            return _power(node.base, node.exp, to)
        if is_mark(node):
            return derivative(node)
        if isinstance(node, AppliedUndef):
            return f"U.{node.func.__name__}({to(node.args[0])})"
        name = node.func.__name__
        if name == "Piecewise":
            text = "NaN"
            for value, condition in reversed(node.args):
                text = f"({_condition(condition, to)} ? {to(value)} : {text})"
            return text
        arguments = [to(part) for part in node.args]
        if name == "log":
            text = f"Math.log({arguments[0]})"
            return text if len(arguments) == 1 else f"({text}/Math.log({arguments[1]}))"
        if name in RECIPROCAL:
            return f"(1/Math.{RECIPROCAL[name]}({arguments[0]}))"
        if name in OF_RECIPROCAL:
            return f"Math.{OF_RECIPROCAL[name]}(1/{arguments[0]})"
        if name in SIMPLE:
            return f"{SIMPLE[name]}({', '.join(arguments)})"
        raise NotDrawable(f"{name} cannot be drawn.")

    text = to(expr)
    return f"S.finite({text}, () => {_wide(expr, to)})" if _can_overflow(expr) else text
