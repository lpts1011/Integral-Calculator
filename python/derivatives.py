"""Work out the derivatives in a formula.

The reader writes d/dx (x^2) as Derive(x^2, x, 1) and f''(2x) as Prime(f(2x), 2).
Here they become formulas. The page needs more than the formula: ln(x) has the slope
1/x only where ln(x) has a value, and |x| has none at 0 (see Slope).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from solving import S, expand, latex, together
from solving.core import Add, Mul, Pow
from solving.core.exprtools import factor_terms
from solving.core.function import AppliedUndef, count_ops
from solving.core.numbers import Float
from solving.core.relational import Relational
from solving.core.symbol import Symbol
from solving.functions import Abs, Piecewise, ceiling, floor, log, sec, sign, tan
from solving.functions.elementary.miscellaneous import Max, Min
from solving.polys import factor
from solving.simplify.radsimp import radsimp

DERIVE, PRIME = "Derive", "Prime"
MARKS = frozenset({DERIVE, PRIME})
MOST_ORDERS = 10
# A longer formula is not worth waiting for; above the second number it is not tidied.
LONGEST = 3000
TIDY = 80
READABLE = 60


class NoDerivative(ValueError):
    """Why there is no derivative, in words for the reader."""


def is_mark(node) -> bool:
    return isinstance(node, AppliedUndef) and node.func.__name__ in MARKS


def has_mark(expr) -> bool:
    return any(is_mark(node) for node in expr.atoms(AppliedUndef))


# ---- the rules ----


def _slope(expr, x):
    if not expr.has(x):
        return S.Zero
    if expr == x:
        return S.One
    if isinstance(expr, Add):
        return Add(*(_slope(part, x) for part in expr.args))
    if isinstance(expr, Mul):
        parts = expr.args
        return Add(
            *(Mul(*parts[:i], _slope(part, x), *parts[i + 1 :]) for i, part in enumerate(parts))
        )
    if isinstance(expr, Pow):
        base, exponent = expr.as_base_exp() if expr.base is S.Exp1 else (expr.base, expr.exp)
        if not exponent.has(x):
            return exponent * base ** (exponent - 1) * _slope(base, x)
        return expr * (log(base) * _slope(exponent, x) + exponent * _slope(base, x) / base)
    if isinstance(expr, Piecewise):
        return Piecewise(*((_slope(value, x), condition) for value, condition in expr.args))
    if isinstance(expr, (Max, Min)):
        first, rest = expr.args[0], expr.func(*expr.args[1:])
        first_wins = first > rest if isinstance(expr, Max) else first < rest
        return Piecewise((_slope(first, x), first_wins), (_slope(rest, x), True))
    if isinstance(expr, (sign, floor, ceiling)):
        return S.Zero
    name = expr.func.__name__
    if name in {"gamma", "zeta"} or len(expr.args) != 1:
        raise NoDerivative(f"The derivative of {name} cannot be drawn.")
    inside = expr.args[0]
    if isinstance(expr, log) and isinstance(inside, Abs):
        # ln|u| has the slope of ln(u), on both sides of 0.
        inside = inside.args[0]
        return _slope(inside, x) / inside
    outer = sign(inside) if isinstance(expr, Abs) else expr.fdiff(1)
    return outer * _slope(inside, x)


@lru_cache(maxsize=512)
def derivatives(expr, x, order: int) -> tuple:
    """The first, second, ... derivative with respect to the letter x."""
    found = []
    for _ in range(order):
        expr = _slope(expr, x)
        if count_ops(expr) > LONGEST:
            raise NoDerivative("This derivative is too long.")
        found.append(expr)
    return tuple(found)


def _careful(expr, x) -> list:
    """What is zero where a corner or a jump may be."""
    found = []
    for node in expr.atoms(Abs, sign, floor, ceiling, Max, Min, Piecewise):
        if not node.has(x):
            continue
        if isinstance(node, (Abs, sign)):
            found.append(node.args[0])
        elif isinstance(node, (floor, ceiling)):
            # Zero at whole numbers, and near them from both sides.
            found += [node.args[0] - floor(node.args[0]), node.args[0] - ceiling(node.args[0])]
        elif isinstance(node, Piecewise):
            found += [part.lhs - part.rhs for part in node.atoms(Relational)]
        else:
            args = node.args
            found += [a - b for i, a in enumerate(args) for b in args[i + 1 :]]
    return [item for item in dict.fromkeys(found) if item.has(x)]


# ---- the derivatives of a sheet ----


@dataclass
class Slope:
    """One derivative as the page needs it.

    ``value`` is the formula in ``variable``, to be taken at ``at``. It counts only
    where ``function`` and the ``lower`` derivatives have a value. Where one of
    ``careful`` is zero, both sides must agree as well."""

    at: object
    variable: Symbol
    value: object
    function: object
    lower: tuple
    careful: list


class Definitions:
    """What the sheet defines: functions as {name: (its variable, its formula)} and
    values as {name: its formula}."""

    def __init__(self, functions: dict, values: dict | None = None):
        self.functions = functions
        self.values = values or {}

    def _values_with(self, expr, letter):
        """The formula with every value written out that depends on the letter: a^2 for b
        in d/da, when another line says b = a^2."""
        found = {}
        for symbol in expr.free_symbols - {letter}:
            if symbol.name in self.values:
                value = self._values_with(self.plain(self.values[symbol.name]), letter)
                if value.has(letter):
                    found[symbol] = value
        return expr.xreplace(found) if found else expr

    def plain(self, expr):
        """The formula with all derivatives and all functions of the sheet written out."""
        if not expr.args:
            return expr
        if is_mark(expr):
            slope = self.slope(expr)
            return slope.value.subs(slope.variable, slope.at)
        if isinstance(expr, AppliedUndef):
            letter, body = self.functions[expr.func.__name__]
            return self.plain(body).subs(Symbol(letter), self.plain(expr.args[0]))
        return expr.func(*(self.plain(part) for part in expr.args))

    def slope(self, mark) -> Slope:
        if mark.func.__name__ == DERIVE:
            function, variable, order = mark.args
            at = variable
        else:
            call, order = mark.args
            variable = Symbol(self.functions[call.func.__name__][0])
            function, at = call.func(variable), self.plain(call.args[0])
        whole = self._values_with(self.plain(function), variable)
        found = derivatives(whole, variable, int(order))
        careful = [item for part in (whole, *found[:-1]) for item in _careful(part, variable)]
        return Slope(at, variable, found[-1], function, found[:-1], list(dict.fromkeys(careful)))


# ---- the formula to show ----


def _whole_numbers(expr):
    """3.0 as 3."""
    return expr.xreplace({f: S(int(f)) for f in expr.atoms(Float) if float(f).is_integer()})


@lru_cache(maxsize=512)
def shown(expr) -> str:
    """The formula as LaTeX, in the shortest of a few ways to write it; "" if it is too
    long to stand under a line."""
    expr = _whole_numbers(expr)
    if count_ops(expr) <= TIDY:
        ways = [expr, factor_terms(expr)]
        if not expr.free_symbols:
            # A number with roots: -5 - 4√2 instead of fractions in fractions.
            ways.append(expand(radsimp(together(expr))))
        if len(expr.free_symbols) == 1 and expr.is_rational_function(*expr.free_symbols):
            ways.append(factor(expr))
        ways = [
            way.replace(
                lambda part: (
                    isinstance(part, Add)
                    and len(part.args) == 2
                    and part.args[0] == 1
                    and isinstance(part.args[1], Pow)
                    and part.args[1].exp == 2
                    and isinstance(part.args[1].base, tan)
                ),
                lambda part: sec(part.args[1].base.args[0]) ** 2,
            )
            for way in ways
        ]
        expr = min(ways, key=count_ops)
    if count_ops(expr) > READABLE:
        return ""
    return latex(expr, ln_notation=True)
