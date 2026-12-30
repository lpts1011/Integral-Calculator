"""How the desktop runs Giac: the giac program of the passagemath-giac wheel.

It runs as a subprocess, so a slow or crashing Giac never takes the app down. The
browser has its own module of this name (browser/giac_process.py).
"""

import importlib.util
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from functools import cache
from pathlib import Path

PROGRAM_SECONDS = 4.5


@cache
def giac_program():
    """The bundled giac program: inside the app when frozen, else the installed wheel.

    None on Windows: the passagemath-giac wheel is built for macOS and Linux only.
    """
    if sys.platform == "win32":
        return None
    if getattr(sys, "frozen", False):
        path = Path(getattr(sys, "_MEIPASS", "")) / "giac" / "sage_wheels" / "bin" / "giac"
        if path.is_file():
            return path
        runtime = Path(sys.executable).resolve().parents[3] / "giac-runtime"
        program = runtime / "sage_wheels" / "bin" / "giac"
        if program.is_file():
            return program
        installed = shutil.which("giac")
        return Path(installed) if installed else None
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


def _limit_program(seconds):
    """Limits set in the giac process itself, so they hold even if the worker that started it dies."""

    def limit():
        import resource  # Not on Windows, where Giac is never started.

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


def run_giac(command, timeout=PROGRAM_SECONDS, *, report_timeout=False):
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
            if report_timeout:
                raise TimeoutError("Giac timed out") from None
            return None
        finally:
            restore()
    if process.returncode != 0:
        return None
    lines = [
        line.strip() for line in output.splitlines() if line.strip() and not line.startswith("//")
    ]
    return lines[-1] if lines else None
