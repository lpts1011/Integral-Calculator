"""Giac, the computer algebra system behind KhiCAS, as a fallback for exact integrals.

The passagemath-giac wheel ships a standalone ``giac`` program. It runs as a
subprocess, so a slow or crashing Giac never takes the app down. Odd roots are
written with Giac's ``surd`` so it uses the app's real-root convention; every
answer is checked numerically before it is shown.
"""

import importlib.util
import math
import os
import resource
import signal
import subprocess
import sys
import tempfile
import threading
import time
from functools import cache
from pathlib import Path

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

from solving import (
    Abs,
    E,
    Float,
    Function,
    I,
    Mul,
    Pow,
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


def _odd_root_factor(factor):
    """(u, p, q) for a factor Abs(u)**(p/q) with odd q > 1, else None."""
    if factor.is_Pow and isinstance(factor.base, Abs):
        exp = factor.exp
        if exp.is_Rational and exp.q > 1 and exp.q % 2:
            return factor.base.args[0], exp.p, exp.q
    return None


def _fold_real_root(product):
    factors = list(product.args)
    for factor in factors:
        found = _odd_root_factor(factor)
        if found is None:
            continue
        base, p, q = found
        if p % 2 == 0:
            factors.remove(factor)
            return Mul(*factors, _Surd(base, q) ** p)
        for partner in (sign(base), Pow(sign(base), -1)):
            if partner in factors:
                factors.remove(factor)
                factors.remove(partner)
                return Mul(*factors, _Surd(base, q) ** p)
    return product


def _surd_form(expr):
    """The app writes a real odd root as Abs(u)**(p/q)*sign(u); Giac writes surd(u, q)**p."""
    expr = expr.replace(
        lambda e: _odd_root_factor(e) is not None and e.exp.p % 2 == 0,
        lambda e: _Surd(e.base.args[0], e.exp.q) ** e.exp.p,
    )
    previous = None
    while previous != expr:
        previous = expr
        expr = expr.replace(lambda e: e.is_Mul and e.has(sign), _fold_real_root)
    return expr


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


def _limit_program(seconds):
    """Limits set in the giac process itself, so they hold even if the worker that started it dies."""

    def limit():
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
        signal.alarm(seconds)

    return limit


def _stop_with_worker(process):
    """Kill giac when the worker is terminated (Cancel or the time budget).

    Returns a function that restores the previous handler.
    """
    if threading.current_thread() is not threading.main_thread():
        return lambda: None
    previous = signal.getsignal(signal.SIGTERM)

    def terminate(signum, frame):
        process.kill()
        signal.signal(signal.SIGTERM, previous)
        os.kill(os.getpid(), signal.SIGTERM)

    signal.signal(signal.SIGTERM, terminate)
    return lambda: signal.signal(signal.SIGTERM, previous)


def run_giac(command, timeout=PROGRAM_SECONDS):
    """The last output line of ``giac '<command>'``, or None if it fails or runs too long."""
    program = giac_program()
    if program is None:
        return None
    # giac writes session.tex into its working folder.
    with tempfile.TemporaryDirectory(prefix="giac-") as folder:
        try:
            process = subprocess.Popen(
                [str(program), command],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                cwd=folder,
                start_new_session=True,
                preexec_fn=_limit_program(math.ceil(timeout) + 1),
            )
        except OSError:
            return None
        restore = _stop_with_worker(process)
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            return None
        finally:
            restore()
    if process.returncode != 0:
        return None
    lines = [
        line.strip() for line in output.splitlines() if line.strip() and not line.startswith("//")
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


def _exact_limit(value):
    from solving import nsimplify

    return nsimplify(value, rational=True) if value.has(Float) else value


def giac_integral(func_text, lower, upper):
    """A checked exact integral from Giac as text, or None.

    Empty limits mean the indefinite integral.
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
    run_text = run_giac(command)
    form = from_giac(run_text)
    if form is None or form.has(Float):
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
        readable = _readable_antiderivative(run_text)
        if readable is not None and _antiderivative_matches(expr, _as_real(readable)):
            form = readable
    return sstr(form)


def _as_real(expr):
    from real_roots import real_odd_roots

    return real_odd_roots(expr, min(SAMPLE_POINTS), max(SAMPLE_POINTS))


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


def warm_up_giac():
    """Run Giac once so the first real request does not pay for loading its libraries."""
    if giac_available():
        run_giac("1", timeout=30)
