"""Giac, the computer algebra system behind KhiCAS, as a fallback for exact integrals.

The passagemath-giac wheel ships a standalone ``giac`` program. It runs as a
subprocess, so a slow or crashing Giac never takes the app down. Odd roots are
written with Giac's ``surd`` so it uses the app's real-root convention; every
answer is checked numerically before it is shown.
"""

import importlib.util
import math
import subprocess
import sys
import time
from functools import cache
from pathlib import Path

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

from solving import (
    Abs,
    E,
    I,
    Rational,
    erf,
    log,
    oo,
    pi,
    real_root,
    sign,
    sqrt,
    sstr,
)
from solving.parsing.solving_parser import convert_xor, parse_expr, standard_transformations
from solving.printing.str import StrPrinter

GIAC_BUDGET_SECONDS = 5.0
PROGRAM_SECONDS = 4.5
REJECTED_WORDS = ("integrate", "undef", "?", "infinity", "NaN", "Integral")
SAMPLE_POINTS = (-2.3, -0.7, 0.4, 1.3, 2.9)


@cache
def giac_program():
    """The bundled giac program: inside the app when frozen, else the installed wheel."""
    if getattr(sys, "frozen", False):
        path = Path(getattr(sys, "_MEIPASS", "")) / "giac" / "sage_wheels" / "bin" / "giac"
        return path if path.is_file() else None
    try:
        spec = importlib.util.find_spec("passagemath_giac")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.submodule_search_locations:
        return None
    package = Path(next(iter(spec.submodule_search_locations)))
    path = package.parent / "sage_wheels" / "bin" / "giac"
    return path if path.is_file() else None


def giac_available():
    return giac_program() is not None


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
            powered = root if magnitude == 1 else f"{root}^{magnitude}"
            return f"1/{powered}" if p < 0 else powered
        return f"({self._print(base)})^({self._print(exp)})"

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


def to_giac(expr):
    """Giac text for an expression, with odd roots as real roots (surd)."""
    return _GiacPrinter().doprint(expr)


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


def run_giac(command, timeout=PROGRAM_SECONDS):
    """The last output line of ``giac '<command>'``, or None if it fails or runs too long."""
    program = giac_program()
    if program is None:
        return None
    try:
        done = subprocess.run(
            [str(program), command],
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    lines = [
        line.strip()
        for line in done.stdout.splitlines()
        if line.strip() and not line.startswith("//")
    ]
    return lines[-1] if lines else None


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


def _antiderivative_matches(expr, form):
    from mpmath import mp
    from real_roots import real_odd_roots

    from solving import lambdify

    # Real roots appear as Abs(u)**(1/q)*sign(u), which differentiate badly
    # symbolically, so the answer is differentiated numerically at 30 digits.
    real = real_odd_roots(expr, min(SAMPLE_POINTS), max(SAMPLE_POINTS))
    function = lambdify(x_sym, real, "mpmath")
    primitive = lambdify(x_sym, form, "mpmath")
    checked = 0
    for point in SAMPLE_POINTS:
        try:
            with mp.workdps(30):
                wanted = complex(function(mp.mpf(point)))
                got = complex(mp.diff(primitive, mp.mpf(point)))
        except (TypeError, ValueError, ZeroDivisionError, ArithmeticError):
            continue
        if not all(math.isfinite(v.real) and math.isfinite(v.imag) for v in (wanted, got)):
            continue
        if abs(wanted.imag) > 1e-12 * (1 + abs(wanted.real)):
            continue
        if abs(got - wanted) > 1e-8 * (1 + abs(wanted)):
            return False
        checked += 1
    return checked >= 3


def giac_integral(func_text, lower, upper):
    """A checked exact integral from Giac as text, or None.

    Empty limits mean the indefinite integral.
    """
    from formatting import tidy_result

    expr = evaluate_symbolic_function(func_text)
    definite = bool(lower.strip()) and bool(upper.strip())
    if definite:
        lo, hi = parse_input_to_solving(lower), parse_input_to_solving(upper)
        command = f"integrate({to_giac(expr)},x,{to_giac(lo)},{to_giac(hi)})"
    else:
        command = f"integrate({to_giac(expr)},x)"
    form = from_giac(run_giac(command))
    if form is None:
        return None
    if definite:
        if form.free_symbols:
            return None
        value = _real_value(form)
        if value is None or not _definite_matches(expr, lo, hi, func_text, lower, upper, value):
            return None
        form = tidy_result(form)
        if form.has(I):
            form = form.expand(complex=True)
            if form.has(I):
                return None
    elif form.free_symbols - {x_sym} or not _antiderivative_matches(expr, form):
        return None
    else:
        form = tidy_result(form)
    return sstr(form)


def giac_integrate(context, cancel=None):
    """Giac's checked answer for an Auto calculation, within its time budget, or None."""
    check_cancelled(cancel)
    if not giac_available():
        return None
    args = (context["giac_func"], context["lower"], context["upper"])
    try:
        deadline = time.monotonic() + GIAC_BUDGET_SECONDS
        return run_isolated(
            giac_integral, args, timeout=GIAC_BUDGET_SECONDS, cancel=cancel, deadline=deadline
        )
    except CalculationCancelled:
        raise
    except Exception:
        return None
