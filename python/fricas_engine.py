"""Run an optional local FriCAS and accept only verified exact expressions."""

import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from integration_engine import CalculationCancelled, check_cancelled
from parser_utils import SAFE_LOCALS, evaluate_symbolic_function, parse_input_to_solving, x_sym
from symbolic_service import run_isolated

from solving import Abs, Float, I, Integral, Piecewise, Pow, oo, sign, simplify, sstr
from solving.printing.str import StrPrinter

BUDGET_SECONDS = 7.0
ANSWER = re.compile(r'^\s*\(\d+\)\s*"([0-9A-Za-z%*+()/^ .,\n-]+)"\s*Type: String', re.M)
WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")


def _wheel_runtime(root):
    targets = sorted((root / "sage_wheels/lib/fricas/target").glob("*/bin/FRICASsys"))
    modules = sorted((root / "sage_wheels/lib").glob("ecl-*/cmp.fas"))
    libs = root / "passagemath_fricas/.dylibs"
    if len(targets) == len(modules) == 1 and libs.is_dir():
        env = dict(
            os.environ,
            FRICAS=str(targets[0].parent.parent),
            ECLDIR=str(modules[0].parent) + "/",
            # ECL modules must share the copy of libecl loaded by FRICASsys.
            DYLD_LIBRARY_PATH=str(libs),
        )
        return [str(targets[0])], env
    return None


def fricas_command():
    staged = os.environ.get("INTEGRAL_CALCULATOR_FRICAS_RUNTIME")
    if getattr(sys, "frozen", False):
        local_runtime = Path(sys.executable).resolve().parents[3] / "fricas-runtime"
    else:
        local_runtime = Path(__file__).resolve().parent / "build/fricas-wheel/runtime"
    if staged:
        return _wheel_runtime(Path(staged).expanduser().resolve())
    if runtime := _wheel_runtime(local_runtime):
        return runtime
    packaged = importlib.util.find_spec("passagemath_fricas")
    if packaged and packaged.submodule_search_locations:
        root = Path(next(iter(packaged.submodule_search_locations))).parent
        runtime = _wheel_runtime(root)
        if runtime:
            return runtime
    program = shutil.which("fricas")
    if program is None and Path("/opt/homebrew/bin/fricas").is_file():
        program = "/opt/homebrew/bin/fricas"
    if program:
        return [program, "-nosman", "-noht", "-noclef"], None
    return None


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
