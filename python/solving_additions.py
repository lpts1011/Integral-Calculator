"""Two things the bundled SymPy lacks: Glaisher's constant, and huge numbers written as powers
or factorials.

``install`` runs when ``parser_utils`` is imported, so that every process and every
parser and printer agrees.
"""

from __future__ import annotations

import math

from mpmath.libmp import mpf_glaisher

import solving
from solving.core.numbers import Integer, NumberSymbol
from solving.core.singleton import Singleton
from solving.ntheory import primerange
from solving.printing.latex import LatexPrinter
from solving.printing.str import StrPrinter

# A number is written as a power from about 1000 digits. Python stops at 4300.
_LONG_BITS = 3300


class Glaisher(NumberSymbol, metaclass=Singleton):
    """A = 1.28242712910062..., with log(A) = 1/12 - zeta'(-1)."""

    is_real = True
    is_positive = True
    is_negative = False
    is_irrational = None
    is_number = True
    __slots__ = ()

    def __int__(self):
        return 1

    def _as_mpf_val(self, prec):
        return mpf_glaisher(prec, "n")

    def approximation_interval(self, number_cls):
        if issubclass(number_cls, Integer):
            return Integer(1), Integer(2)
        return None

    def _sympystr(self, printer):
        return "Glaisher"

    def _latex(self, printer):
        return r"A_{\mathrm{Glaisher}}"


def as_power(number: int):
    """(factor, base, exponent) with number = factor*base**exponent and short parts, or None."""
    if number.bit_length() < _LONG_BITS:
        return None
    rest, powers = number, {}
    for prime in primerange(2, 10_000):
        count = 0
        while rest % prime == 0:
            rest //= prime
            count += 1
        if count:
            powers[prime] = count
        if rest == 1:
            break
    large = [count for count in powers.values() if count > 40]
    if not large or rest.bit_length() > 64:
        return None
    exponent = min(large)
    base = math.prod(prime ** (count // exponent) for prime, count in powers.items())
    factor = rest * math.prod(prime ** (count % exponent) for prime, count in powers.items())
    short = factor.bit_length() < 200 and base.bit_length() < 200
    return (factor, base, exponent) if short else None


def as_factorial(number: int):
    """n with n! == number, or None; for long numbers only."""
    if number.bit_length() < _LONG_BITS or number.bit_length() > 200_000:
        return None
    wanted = number.bit_length() * math.log(2)
    low, high = 1, 100_000
    while low < high:
        middle = (low + high) // 2
        if math.lgamma(middle + 1) < wanted - 1:
            low = middle + 1
        else:
            high = middle
    return next((n for n in range(low - 1, low + 3) if math.factorial(n) == number), None)


def _text(number: int) -> str:
    if (n := as_factorial(abs(number))) is not None:
        return f"{'-' if number < 0 else ''}factorial({n})"
    found = as_power(abs(number))
    if found is None:
        return str(number)
    factor, base, exponent = found
    sign = "-" if number < 0 else ""
    return f"{sign}{f'{factor}*' if factor != 1 else ''}{base}**{exponent}"


def _latex_text(number: int) -> str:
    if (n := as_factorial(number)) is not None:
        return f"{n}!"
    found = as_power(abs(number))
    if found is None:
        return str(number)
    factor, base, exponent = found
    front = rf"{factor} \cdot " if factor != 1 else ""
    return rf"{front}{base}^{{{exponent}}}"


def _is_long(expr) -> bool:
    return max(abs(expr.p).bit_length(), expr.q.bit_length()) >= _LONG_BITS


def install() -> None:
    if getattr(solving, "Glaisher", None) is not None:
        return
    solving.Glaisher = solving.S.Glaisher
    solving.__all__ = [*solving.__all__, "Glaisher"]
    plain_integer, plain_rational = StrPrinter._print_Integer, StrPrinter._print_Rational
    latex_rational = LatexPrinter._print_Rational

    def print_integer(self, expr):
        return _text(expr.p) if _is_long(expr) else plain_integer(self, expr)

    def print_rational(self, expr):
        if not _is_long(expr):
            return plain_rational(self, expr)
        bottom = _text(expr.q)
        return f"{_text(expr.p)}/{f'({bottom})' if '*' in bottom else bottom}"

    def print_latex_rational(self, expr):
        if not _is_long(expr):
            return latex_rational(self, expr)
        sign = "- " if expr.p < 0 else ""
        if expr.q == 1:
            return sign + _latex_text(abs(expr.p))
        return rf"{sign}\frac{{{_latex_text(abs(expr.p))}}}{{{_latex_text(expr.q)}}}"

    StrPrinter._print_Integer = print_integer
    StrPrinter._print_Rational = print_rational
    LatexPrinter._print_Rational = print_latex_rational


install()

__all__ = ["Glaisher", "as_factorial", "as_power", "install"]
