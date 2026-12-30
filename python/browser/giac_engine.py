"""Giac, the computer algebra system behind Xcas, for exact integrals the others miss.

Giac runs beside Python in the same worker, compiled to WebAssembly (web/giac.js), and
the worker connects it here. Odd roots are written with Giac's ``surd`` so it uses the
calculator's real-root convention; every answer is checked numerically before it is shown.
"""

import math
from collections.abc import Callable

from answer_checks import CHECK_RANGE, antiderivative_matches
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from time_limits import time_limit

from solving import (
    Abs,
    E,
    EulerGamma,
    Float,
    Function,
    I,
    Pow,
    Rational,
    erf,
    gamma,
    log,
    oo,
    pi,
    real_root,
    sign,
    sqrt,
    sstr,
    zeta,
)
from solving.parsing.solving_parser import convert_xor, parse_expr, standard_transformations
from solving.printing.str import StrPrinter

PROGRAM_SECONDS = 4.5
# For reading and checking what Giac said.
CHECK_SECONDS = 5.0
REJECTED_WORDS = ("integrate", "undef", "?", "infinity", "NaN", "Integral", "rootof")
# What the worker answers when Giac ran out of time.
TIMED_OUT = "timed out"

_run: Callable[[str, float], str | None] | None = None


def connect(run) -> None:
    """``run(command, seconds)`` gives Giac's text, TIMED_OUT, or None when it failed."""
    global _run
    _run = run


def giac_available() -> bool:
    return _run is not None


class _GiacPrinter(StrPrinter):
    def _print_Pow(self, expr, rational=False):
        base, exp = expr.as_base_exp()
        if exp.is_Rational and not exp.is_Integer:
            p, q = exp.p, exp.q
            if q % 2:
                root = f"surd({self._print(base)},{q})"
            elif q == 2:
                root = f"sqrt({self._print(base)})"
            else:
                root = f"({self._print(base)})^(1/{q})"
            magnitude = abs(p)
            if magnitude == 1:
                powered = root
            elif root.startswith("("):
                # Giac reads a^b^c as a^(b^c), so group the root first.
                powered = f"({root})^{magnitude}"
            else:
                powered = f"{root}^{magnitude}"
            return f"1/{powered}" if p < 0 else powered
        shown_base = self._print(base)
        if not (base.is_Symbol or base.is_Function or (base.is_Integer and base > 0)):
            shown_base = f"({shown_base})"
        shown_exp = self._print(exp)
        if not (exp.is_Integer and exp > 0):
            shown_exp = f"({shown_exp})"
        return f"{shown_base}^{shown_exp}"

    def _print_log(self, expr):
        return f"ln({self._print(expr.args[0])})"

    def _print_Infinity(self, expr):
        return "inf"

    def _print_NegativeInfinity(self, expr):
        return "-inf"

    def _print_Exp1(self, expr):
        return "e"

    def _print_ImaginaryUnit(self, expr):
        return "i"

    def _print_Abs(self, expr):
        return f"abs({self._print(expr.args[0])})"


_Surd = Function("surd")


def _surd_form(expr):
    """The app writes a real odd root as Abs(u)**(p/q)*sign(u); Giac writes surd(u, q)**p."""
    from real_roots import fold_real_roots

    return fold_real_roots(expr, _Surd)


def to_giac(expr):
    """Giac text for an expression, with odd roots as real roots (surd)."""
    return _GiacPrinter().doprint(_surd_form(expr))


def _surd(base, degree):
    degree = int(degree)
    if base.is_number:
        return real_root(base, degree)
    if degree % 2 == 0:
        return base ** Rational(1, degree)
    return Abs(base) ** Rational(1, degree) * sign(base)


_NAMES = {
    "surd": _surd,
    "ln": log,
    "inf": oo,
    "i": I,
    "e": E,
    "pi": pi,
    "abs": Abs,
    "erf": erf,
    "sqrt": sqrt,
    "Zeta": zeta,
    "Gamma": gamma,
    "euler_gamma": EulerGamma,
    "x": x_sym,
}


def from_giac(text):
    """The expression for Giac's output, or None for anything that is not an answer."""
    text = (text or "").strip()
    if not text or any(word in text for word in REJECTED_WORDS):
        return None
    try:
        return parse_expr(
            text,
            local_dict=dict(_NAMES),
            transformations=(*standard_transformations, convert_xor),
        )
    except Exception:
        return None


def run_giac(command, timeout=PROGRAM_SECONDS, *, report_timeout=False):
    """Giac's answer to the command as text, or None if it fails or runs too long."""
    if _run is None:
        return None
    text = _run(command, timeout)
    if text == TIMED_OUT:
        if report_timeout:
            raise TimeoutError("Giac timed out")
        return None
    return text or None


def _real_value(form):
    value = complex(form.evalf(30))
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return None
    return value.real


def _definite_matches(expr, lower, upper, func_text, lower_text, upper_text, value):
    from real_roots import real_odd_roots
    from symbolic_methods import (
        DivergenceSuspected,
        _agree,
        contradicting_numeric_value,
        numerical_fallback,
    )

    lo, hi = float(lower), float(upper)
    if math.isfinite(lo) and math.isfinite(hi):
        real = real_odd_roots(expr, lo, hi)
        try:
            return contradicting_numeric_value(real, lo, hi, value) is None
        except DivergenceSuspected:
            return False
    # The quadrature check skips infinite limits, so compare with the
    # numerical value directly.
    real = real_odd_roots(expr, lo, hi)
    try:
        numeric, _ = numerical_fallback(sstr(real), lower_text, upper_text)
    except Exception:
        return False
    return numeric is not None and _agree(numeric, value)


def _exact_limit(value):
    from solving import nsimplify

    return nsimplify(value, rational=True) if value.has(Float) else value


def giac_integral(func_text, lower, upper, checked=True):
    """A checked exact integral from Giac as text, or None.

    Empty limits mean the indefinite integral. ``checked=False`` skips the
    numerical checks, for a caller that checks the answer and shows the verdict.
    """
    from formatting import tidy_result

    expr = evaluate_symbolic_function(func_text)
    definite = bool(lower.strip()) and bool(upper.strip())
    if definite:
        # Decimal limits are sent as fractions; with floats Giac answers numerically.
        lo, hi = (_exact_limit(parse_input_to_solving(v)) for v in (lower, upper))
        command = f"integrate({to_giac(expr)},x,{to_giac(lo)},{to_giac(hi)})"
    else:
        command = f"integrate({to_giac(expr)},x)"
    run_text = run_giac(command, report_timeout=not checked)
    form = from_giac(run_text)
    if form is None or form.has(Float):
        return None
    if definite:
        if form.free_symbols:
            return None
        value = _real_value(form)
        if value is None:
            return None
        if checked and not _definite_matches(expr, lo, hi, func_text, lower, upper, value):
            return None
        form = tidy_result(form)
        if form.has(I):
            form = form.expand(complex=True)
            if form.has(I):
                return None
    elif form.free_symbols - {x_sym} or (checked and not antiderivative_matches(expr, form)):
        return None
    else:
        readable = _readable_antiderivative(run_text)
        if readable is not None and antiderivative_matches(expr, _as_real(readable)):
            form = readable
    return sstr(form)


def _as_real(expr):
    from real_roots import real_odd_roots

    return real_odd_roots(expr, *CHECK_RANGE)


def _readable_antiderivative(text):
    """The antiderivative written the way the user writes roots: x^(1/3), not Abs and sign.

    The app reads u^(1/q) with odd q as the real root, so this is the same
    function. Simplifying with each root held as an opaque function keeps the
    engine from rewriting it into its own complex branch.
    """
    from formatting import tidy_result

    try:
        opaque = parse_expr(
            text,
            local_dict={**_NAMES, "surd": _Surd},
            transformations=(*standard_transformations, convert_xor),
        )
        opaque = tidy_result(opaque)
        return opaque.replace(
            lambda e: e.func == _Surd,
            lambda e: (
                real_root(e.args[0], e.args[1])
                if e.args[0].is_number
                else Pow(e.args[0], Rational(1, int(e.args[1])))
            ),
        )
    except Exception:
        return None


def giac_answer(context):
    """Giac's checked answer for an Auto calculation, or None."""
    form = None
    if giac_available():
        with time_limit(CHECK_SECONDS):
            try:
                form = giac_integral(context["original_func"], context["lower"], context["upper"])
            except Exception:
                form = None
    return form
