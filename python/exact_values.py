"""The exact value of a line of the sheet that is a number: sqrt(2)/2 for sin(pi/4).

The page has the decimal at once. This says what stands before it, or nothing when the exact
form would only repeat what was typed, as for ln(2), or says nothing to a reader.
"""

from __future__ import annotations

import contextlib
import math
import re

from formatting import ELEMENTARY_FUNCTIONS
from parser_utils import SAFE_LOCALS

from solving import (
    Add,
    Float,
    Function,
    I,
    Integer,
    Pow,
    Rational,
    exp,
    factorial,
    gamma,
    nan,
    oo,
    postorder_traversal,
    preorder_traversal,
    radsimp,
    simplify,
    sqrtdenest,
    together,
    zoo,
)
from solving.functions.elementary.hyperbolic import HyperbolicFunction
from solving.functions.elementary.trigonometric import (
    InverseTrigonometricFunction,
    TrigonometricFunction,
)
from solving.parsing.solving_parser import parse_expr
from solving.printing.latex import LatexPrinter

SECONDS = 1.5
READABLE = ELEMENTARY_FUNCTIONS | {"gamma", "zeta", "erf", "erfc", "floor", "ceiling"}
MOST_OPERATIONS = 60
MOST_DIGITS = 40
MOST_DIGITS_ON_THE_WAY = 3000
# The page shows this many digits of a decimal.
DIGITS = 10


def exact_value(text: str) -> dict | None:
    """{"latex", "value", "decimal"} for a formula without letters, or None. ``decimal`` says
    whether the page's decimal is the value itself, as 0.25 is 1/4."""
    from time_limits import time_limit

    found = None
    with time_limit(SECONDS), contextlib.suppress(Exception):
        found = _found(text.replace("^", "**"))
    return found


def _found(text: str) -> dict | None:
    typed = parse_expr(text, local_dict=dict(SAFE_LOCALS), evaluate=False)
    if _is_endless(typed):
        return None
    expr = parse_expr(text, local_dict=dict(SAFE_LOCALS))
    if expr.free_symbols or expr.has(Float):
        return None
    if expr.has(zoo, nan, oo, -oo):
        return {"latex": r"\text{undefined}", "value": None, "decimal": True}
    form = min(_forms(expr), key=lambda form: (form.count_ops(), len(str(form))))
    form = _with_whole_roots(form)
    if not _says_something(form, expr, typed, text):
        return None
    value = form.evalf(25)
    if not value.is_real or not math.isfinite(value) or (form != 0 and not float(value)):
        return None
    return {"latex": _written(form), "value": float(value), "decimal": _is_short_decimal(form)}


_CALLED = {name for name, value in SAFE_LOCALS.items() if callable(value)} - {"sqrt", "root", "exp"}


def _is_endless(typed) -> bool:
    """9^(9^9) has 370 million digits, and nothing can stop the computer once it began."""
    for part in postorder_traversal(typed):
        if isinstance(part, Pow):
            base, power = (abs(float(side.evalf(5))) for side in part.args)
            if base and power * abs(math.log10(base)) > MOST_DIGITS_ON_THE_WAY:
                return True
        elif isinstance(part, (factorial, gamma)) and abs(part.args[0].evalf(5)) > 1000:
            return True
    return False


def _forms(expr) -> list:
    forms = [expr]
    for change in (
        simplify,
        radsimp,
        sqrtdenest,
        together,
        lambda e: sqrtdenest(simplify(e)),
        lambda e: simplify(e.rewrite(exp)) if e.has(HyperbolicFunction) else e,
    ):
        with contextlib.suppress(Exception):
            form = change(expr)
            # A form that is shown as exact has to be right to the last digit.
            if abs((form - expr).evalf(30, maxn=200)) < Rational(1, 10**20) * (
                1 + abs(expr.evalf())
            ):
                forms.append(form)
    return forms


def _with_whole_roots(form):
    """sqrt(5/8 - sqrt(5)/8) as sqrt(10 - 2*sqrt(5))/4."""

    def root(part):
        inside = part.base.expand()
        for divisor in range(2, 25):
            larger = (inside * divisor**2).expand()
            if all(term.as_coeff_Mul()[0].is_Integer for term in Add.make_args(larger)):
                return Pow(larger, part.exp) * Integer(divisor) ** (-2 * part.exp)
        return part

    return form.replace(
        lambda part: (
            isinstance(part, Pow)
            and abs(part.exp) == Rational(1, 2)
            and part.base.is_Add
            and any(not t.as_coeff_Mul()[0].is_Integer for t in Add.make_args(part.base.expand()))
        ),
        root,
    )


class _Printer(LatexPrinter):
    """sqrt(2) - 1 instead of -1 + sqrt(2)."""

    def _print_Add(self, expr, order=None):
        terms = sorted(
            self._as_ordered_terms(expr, order=order), key=lambda t: t.could_extract_minus_sign()
        )
        text = ""
        for term in terms:
            piece = self._print(term)
            if self._needs_add_brackets(term):
                piece = rf"\left({piece}\right)"
            minus = piece.startswith("-")
            piece = piece.lstrip("- ") if minus else piece
            text += (
                f"-{piece}"
                if minus and not text
                else f" - {piece}"
                if minus
                else f" + {piece}"
                if text
                else piece
            )
        return text


def _written(form) -> str:
    return _Printer({"ln_notation": True}).doprint(form)


def _says_something(form, expr, typed, text) -> bool:
    if form.has(I, Float) or form.count_ops() > MOST_OPERATIONS:
        return False
    if any(type(part).__name__ not in READABLE for part in form.atoms(Function)):
        return False
    if any(len(str(abs(number.p))) > MOST_DIGITS for number in form.atoms(Rational)):
        return False
    # The parser has worked out zeta(2) already.
    called = sum(name in _CALLED for name in re.findall(r"([A-Za-z]\w*)\(", text))
    kept = sum(isinstance(part, Function) for part in preorder_traversal(typed))
    if called <= kept and sorted(_plain(_written(form))) == sorted(_plain(_written(typed))):
        return form.is_Integer  # What was typed already: (sqrt(6) + sqrt(2))/4, ln(2), 1/3.
    # sin(pi/9) is no news for the sine of 20 degrees, nor 180*asin(3/10)/pi for its inverse.
    waves = (TrigonometricFunction, InverseTrigonometricFunction)
    return not form.has(*waves) or form.count_ops() < expr.count_ops()


def _plain(text: str) -> str:
    """The signs of a formula alone, so that the order of its terms does not count."""
    return re.sub(r"\\(?:left|right|cdot)|[\s{}()]", "", text).replace("+", "")


def _is_short_decimal(form) -> bool:
    if not form.is_Rational:
        return False
    if form.is_Integer:
        return True
    return Rational(f"{float(form):.{DIGITS}g}") == form


def exact_values(texts: list[str]) -> list[dict | None]:
    return [exact_value(text) for text in texts]


__all__ = ["exact_value", "exact_values"]
