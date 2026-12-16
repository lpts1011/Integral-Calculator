"""Run an optional local FriCAS and accept only verified exact expressions."""

import os
import re
import signal
import subprocess
import tempfile
import time
from contextlib import suppress

from fricas_session import BUDGET_SECONDS, fricas_command  # noqa: F401 - re-exported
from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import SAFE_LOCALS, evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

from solving import Abs, Float, I, Integral, Piecewise, Pow, oo, sign, simplify, sstr
from solving.printing.str import StrPrinter

ANSWER = re.compile(r'^\s*\(\d+\)\s*"([0-9A-Za-z%*+()/^ .,\n-]+)"\s*Type: String', re.M)
WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")


class _FriCASPrinter(StrPrinter):
    def _print_Pow(self, expr, rational=False):
        return f"({self._print(expr.base)})^({self._print(expr.exp)})"

    def _print_Pi(self, expr):
        return "%pi"

    def _print_Exp1(self, expr):
        return "%e"

    def _print_Abs(self, expr):
        return f"abs({self._print(expr.args[0])})"


def _read_answer(output):
    matches = ANSWER.findall(output)
    if len(matches) != 1:
        return None
    text = "".join(matches[0].split()).replace("%pi", "pi").replace("%e", "e")
    text = re.sub(r"\bpi\(\)", "pi", text)
    if len(text) > 1000 or any(
        word not in SAFE_LOCALS and word != "x" for word in WORD.findall(text)
    ):
        return None
    try:
        return evaluate_symbolic_function(text)
    except ValueError:
        return None


def _stop_group(process):
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def _run(command, invocation):
    executable, env = invocation
    # Keep the algebraic output off. Only the InputForm string is read back.
    source = "\n".join(
        [
            ")set output length 245",
            ")set output algebra off",
            f"answerValue := {command}",
            ")set output algebra on",
            "unparse(answerValue::InputForm)",
            ")quit",
            "",
        ]
    )
    with (
        tempfile.TemporaryDirectory(prefix="fricas-") as folder,
        subprocess.Popen(
            executable,
            cwd=folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
        ) as process,
    ):
        # The isolated Python worker receives SIGTERM on timeout or Cancel.
        def terminate(signum, frame):
            _stop_group(process)
            process.wait()
            raise SystemExit(1)

        previous = signal.signal(signal.SIGTERM, terminate)
        try:
            output, _ = process.communicate(source, timeout=BUDGET_SECONDS - 0.5)
        except subprocess.TimeoutExpired:
            _stop_group(process)
            process.communicate()
            return None
        finally:
            signal.signal(signal.SIGTERM, previous)
    return _read_answer(output) if process.returncode == 0 else None


def _bound(value, printer):
    if value in (oo, -oo):
        return "%plusInfinity" if value == oo else "%minusInfinity"
    if value.has(Float):
        from solving import nsimplify

        value = nsimplify(value, rational=True)
    return printer.doprint(value)


def _fricas_integral(context, invocation):
    expr = evaluate_symbolic_function(context["resolved_func"])
    # FriCAS may choose complex branches for variable odd radicals. The existing
    # real-root methods and Giac handle these, so send only supported inputs.
    if expr.has(Abs, sign, I) or any(
        p.base.has(x_sym) and p.exp.is_Rational and p.exp.q > 1 and p.exp.q % 2
        for p in expr.atoms(Pow)
    ):
        return None
    printer = _FriCASPrinter()
    limits = "x"
    definite = bool(context["lower"] and context["upper"])
    if definite:
        lower, upper = (parse_input_to_solving(context[k]) for k in ("lower", "upper"))
        reverse = lower > upper
        if reverse:
            lower, upper = upper, lower
        limits = f"x=({_bound(lower, printer)})..({_bound(upper, printer)})"
    form = _run(f"integrate({printer.doprint(expr)},{limits})", invocation)
    if form is None or form.has(Float, I, Integral, Piecewise):
        return None
    if definite:
        if form.free_symbols or form.is_finite is not True or form.is_real is not True:
            return None
        return sstr(-form if reverse else form)
    if form.free_symbols - {x_sym} or simplify(form.diff(x_sym) - expr) != 0:
        return None
    return sstr(form)


def fricas_integrate(context, cancel=None):
    """Request a bounded FriCAS fallback; the caller compares definite values."""
    check_cancelled(cancel)
    try:
        invocation = fricas_command()
        if invocation is not None:
            return run_isolated(
                _fricas_integral,
                (context, invocation),
                timeout=BUDGET_SECONDS,
                cancel=cancel,
                deadline=time.monotonic() + BUDGET_SECONDS,
            )
    except CalculationCancelled:
        raise
    except (EOFError, OSError, ValueError, RuntimeError, TimeoutError):
        return None
    return None
