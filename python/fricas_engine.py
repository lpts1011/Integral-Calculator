"""Ask the resident FriCAS for exact integrals and keep only checked answers."""

import re
import time
from contextlib import suppress

import fricas_session
from answer_checks import CHECK_RANGE, antiderivative_matches
from fricas_session import BUDGET_SECONDS, default_session
from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import SAFE_LOCALS, evaluate_symbolic_function, parse_input_to_solving, x_sym
from real_roots import power_form, real_odd_roots

from solving import (
    Abs,
    Chi,
    Ci,
    Ei,
    Expr,
    Float,
    I,
    Integral,
    Piecewise,
    Rational,
    Shi,
    Si,
    besseli,
    besselj,
    besselk,
    bessely,
    digamma,
    erf,
    erfi,
    fresnelc,
    fresnels,
    gamma,
    li,
    oo,
    polylog,
    sign,
    sstr,
    uppergamma,
)
from solving.parsing.solving_parser import convert_xor, parse_expr, standard_transformations
from solving.printing.str import StrPrinter

WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")
ANSWER = re.compile(r'"([^"]*)"\s*Type: String')
MAX_TEXT = 2000


def fricas_command():
    """The FriCAS runtime, looked up through fricas_session (tests patch it there)."""
    return fricas_session.fricas_command()


def _gamma(*args):
    return gamma(*args) if len(args) == 1 else uppergamma(*args)


# FriCAS names that SymPy spells differently. FriCAS's dilog(u) is Li2(1 - u):
# its derivative is log(u)/(1 - u).
FRICAS_NAMES = {
    "fresnelS": fresnels,
    "fresnelC": fresnelc,
    "Ei": Ei,
    "li": li,
    "Si": Si,
    "Ci": Ci,
    "Shi": Shi,
    "Chi": Chi,
    "erf": erf,
    "erfi": erfi,
    "dilog": lambda u: polylog(2, 1 - u),
    "polylog": polylog,
    "Gamma": _gamma,
    "digamma": digamma,
    "besselJ": besselj,
    "besselY": bessely,
    "besselI": besseli,
    "besselK": besselk,
    "abs": Abs,
    "nthRoot": lambda u, n: u ** Rational(1, n),
}


class _FriCASPrinter(StrPrinter):
    def _print_Pow(self, expr, rational=False):
        return f"({self._print(expr.base)})^({self._print(expr.exp)})"

    def _print_Pi(self, expr):
        return "%pi"

    def _print_Exp1(self, expr):
        return "%e"


def from_fricas(text):
    """A SymPy expression for FriCAS InputForm text, or None if anything is unknown."""
    text = "".join(text.split())
    text = re.sub(r"\bpi\(\)", "pi", text).replace("%pi", "pi").replace("%e", "E")
    if not text or len(text) > MAX_TEXT or "%" in text or "::" in text:
        return None
    if any(
        word != "x" and word not in SAFE_LOCALS and word not in FRICAS_NAMES
        for word in WORD.findall(text)
    ):
        return None
    names = {**SAFE_LOCALS, **FRICAS_NAMES, "x": x_sym, "E": SAFE_LOCALS.get("E")}
    try:
        expr = parse_expr(
            text,
            local_dict=names,
            transformations=(*standard_transformations, convert_xor),
            evaluate=True,
        )
    except Exception:
        return None
    if not isinstance(expr, Expr) or expr.has(Float, I, Integral, Piecewise):
        return None
    return expr


def _read_answer(output):
    """The single InputForm answer in a FriCAS transcript (kept for old callers)."""
    matches = ANSWER.findall(output)
    return from_fricas(matches[0]) if len(matches) == 1 else None


def _sendable(func_text):
    """The integrand as FriCAS text, written with ordinary roots, or None."""
    expr = evaluate_symbolic_function(func_text)
    sent = power_form(expr)
    # FriCAS reads odd roots on the principal branch; answers are checked on the
    # app's real branch afterwards. Absolute values and signs it cannot use.
    if sent.has(Abs, sign, I):
        return expr, None
    return expr, _FriCASPrinter().doprint(sent)


class FriCASDiverges(Exception):
    """FriCAS gives an infinite value for a definite integral."""


# FriCAS's InputForm for the two infinities, read as SymPy's.
_INFINITIES = {"plusInfinity()": oo, "minusInfinity()": -oo}


def _ask(lines, cancel, timeout=BUDGET_SECONDS):
    text = default_session().evaluate(lines, timeout=timeout, cancel=cancel)
    if text and "".join(text.split()) in _INFINITIES:
        return _INFINITIES["".join(text.split())]
    return from_fricas(text) if text else None


def fricas_antiderivative(func_text, cancel=None, timeout=BUDGET_SECONDS, *, checked=True):
    """A checked antiderivative from FriCAS as text, or None.

    ``checked=False`` returns FriCAS's answer unchecked, for a caller that
    checks it and shows the verdict. Raises CalculationCancelled and
    TimeoutError from the session.
    """
    expr, sent = _sendable(func_text)
    if sent is None:
        return None
    form = _ask([f"integrate({sent},x)"], cancel, timeout)
    if form is None or form.free_symbols - {x_sym}:
        return None
    if not checked:
        return sstr(form)
    real = real_odd_roots(form, *CHECK_RANGE)
    return sstr(form) if antiderivative_matches(expr, real) else None


def _bound(value, printer):
    if value in (oo, -oo):
        return "%plusInfinity" if value == oo else "%minusInfinity"
    if value.has(Float):
        from solving import nsimplify

        value = nsimplify(value, rational=True)
    return printer.doprint(value)


def _usable(value):
    return (
        isinstance(value, Expr)
        and not value.free_symbols
        and value.is_finite is True
        and value.is_real is True
        and not value.has(Float, I, Integral, Piecewise)
    )


def fricas_definite(func_text, lower, upper, cancel=None, timeout=BUDGET_SECONDS):
    """FriCAS's exact definite integral as text, or None.

    First FriCAS's own definite integral; failing that, its antiderivative F
    with F(b) - F(a) taken here (real roots, one-sided limits in FriCAS for
    infinite or singular ends). The caller compares the value with the
    converged number, which also rejects an antiderivative that jumps inside
    the interval.
    """
    expr, sent = _sendable(func_text)
    if sent is None:
        return None
    a, b = parse_input_to_solving(lower), parse_input_to_solving(upper)
    reverse = bool(a > b)
    if reverse:
        a, b = b, a
    printer = _FriCASPrinter()
    low, high = _bound(a, printer), _bound(b, printer)
    # One time limit for every request below, not one each.
    deadline = time.monotonic() + timeout
    value = _ask([f"integrate({sent},x=({low})..({high}))"], cancel, _left(deadline))
    if value in (oo, -oo):
        raise FriCASDiverges
    if not _usable(value):
        value = _subtracted(sent, a, b, low, high, cancel, deadline)
    if not _usable(value):
        return None
    return sstr(-value if reverse else value)


def _left(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("FriCAS did not finish in time.")
    return remaining


def _subtracted(sent, a, b, low, high, cancel, deadline):
    primitive = _ask([f"integrate({sent},x)"], cancel, _left(deadline))
    if primitive is None or primitive.free_symbols - {x_sym}:
        return None
    ends = []
    for end, text, side in ((b, high, "left"), (a, low, "right")):
        value = None
        if end not in (oo, -oo):
            real = real_odd_roots(primitive, a, b)
            with suppress(Exception):
                value = real.subs(x_sym, end)
        if not _usable(value):
            limit = "" if end in (oo, -oo) else f',"{side}"'
            value = _ask(
                [f"ff := integrate({sent},x)", f"limit(ff,x=({text}){limit})"],
                cancel,
                _left(deadline),
            )
        if not _usable(value) and value not in (oo, -oo):
            return None
        ends.append(value)
    difference = ends[0] - ends[1]
    if difference in (oo, -oo):
        # F tends to infinity at an end, so the integral grows without bound
        # there. Infinity minus infinity (nan) says nothing.
        raise FriCASDiverges
    return difference if _usable(difference) else None


def fricas_integrate(context, cancel=None, timeout=BUDGET_SECONDS):
    """FriCAS's checked answer for an Auto calculation, or None (timeouts too)."""
    check_cancelled(cancel)
    if fricas_command() is None:
        return None
    try:
        if context["lower"] and context["upper"]:
            return fricas_definite(
                context["resolved_func"], context["lower"], context["upper"], cancel
            )
        return fricas_antiderivative(context["resolved_func"], cancel, timeout)
    except CalculationCancelled:
        raise
    except Exception:
        return None


__all__ = [
    "BUDGET_SECONDS",
    "FRICAS_NAMES",
    "FriCASDiverges",
    "fricas_antiderivative",
    "fricas_command",
    "fricas_definite",
    "fricas_integrate",
    "from_fricas",
]
