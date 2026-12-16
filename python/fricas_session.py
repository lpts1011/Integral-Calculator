"""One FriCAS process kept running for the app, so each request pays only its own work.

Starting FriCAS costs about 0.7 s; a warm request takes 0.05–0.4 s. The
session lives in the app process with its own lock, so it never waits behind
the symbolic worker's queue. FriCAS leaves when its input closes, so it also
goes away if the app is killed.
"""

import atexit
import importlib.util
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path

from integration_engine import CalculationCancelled

BUDGET_SECONDS = 7.0
STARTUP_SECONDS = 30.0
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"\s*Type: String', re.S)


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
    """``(argv, env)`` for the best FriCAS available, or None.

    Order: a runtime named by INTEGRAL_CALCULATOR_FRICAS_RUNTIME; in the app,
    the bundled copy and then one next to the app; in a checkout, the local
    build; the installed wheel; Homebrew.
    """
    staged = os.environ.get("INTEGRAL_CALCULATOR_FRICAS_RUNTIME")
    if staged:
        return _wheel_runtime(Path(staged).expanduser().resolve())
    if getattr(sys, "frozen", False):
        places = [
            Path(getattr(sys, "_MEIPASS", "")) / "fricas-runtime",
            Path(sys.executable).resolve().parents[3] / "fricas-runtime",
        ]
    else:
        places = [Path(__file__).resolve().parent / "build/fricas-wheel/runtime"]
    for place in places:
        if runtime := _wheel_runtime(place):
            return runtime
    with suppress(ImportError, ValueError):
        packaged = importlib.util.find_spec("passagemath_fricas")
        if packaged and packaged.submodule_search_locations:
            root = Path(next(iter(packaged.submodule_search_locations))).parent
            if runtime := _wheel_runtime(root):
                return runtime
    program = shutil.which("fricas")
    if program is None and Path("/opt/homebrew/bin/fricas").is_file():
        program = "/opt/homebrew/bin/fricas"
    if program:
        return [program, "-nosman", "-noht", "-noclef"], None
    return None


class FriCASSession:
    """A resident FriCAS; one request at a time."""

    def __init__(self):
        self._lock = threading.Lock()
        self._process = None
        self._folder = None
        self._count = 0

    @property
    def pid(self):
        return self._process.pid if self._process is not None else None

    def evaluate(self, lines, timeout=BUDGET_SECONDS, cancel=None):
        """The InputForm text of the last line's value, or None.

        Raises CalculationCancelled when ``cancel`` is set and TimeoutError
        when FriCAS takes longer than ``timeout``; both stop the process, and
        the next request starts a new one.
        """
        while not self._lock.acquire(timeout=0.05):
            _check(cancel)
        try:
            _check(cancel)
            if self._process is None or self._process.poll() is not None:
                self._start(cancel)
            self._count += 1
            n = self._count
            *setup, last = lines
            text = "\n".join([*setup, f"r{n} := {last};", f"unparse(r{n}::InputForm)", ""])
            try:
                output = self._exchange(text, f"END{n}", timeout, cancel)
            except TimeoutError:
                raise
            except OSError:
                # TimeoutError is an OSError too; only a broken pipe lands here.
                self._kill()
                return None
            if output is None:
                return None
            answers = _STRING.findall(output)
            if len(answers) < 2:
                return None
            # The last string is the end marker; the one before it is the answer,
            # unless unparse failed and nothing was printed for this request.
            answer = "".join(answers[-2].split())
            return answer if answer and not answer.startswith("END") else None
        finally:
            self._lock.release()

    def cancel(self):
        """Stop whatever FriCAS is doing now."""
        self._kill()

    def stop(self):
        with suppress(Exception):
            if self._process is not None and self._process.poll() is None:
                self._process.stdin.close()
                self._process.wait(1)
        self._kill()
        if self._folder is not None:
            self._folder.cleanup()
            self._folder = None

    def _start(self, cancel):
        self._kill()
        invocation = fricas_command()
        if invocation is None:
            raise OSError("FriCAS is unavailable")
        argv, env = invocation
        if self._folder is None:
            self._folder = tempfile.TemporaryDirectory(prefix="fricas-")
        self._process = subprocess.Popen(
            argv,
            cwd=self._folder.name,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            start_new_session=True,
        )
        if self._exchange(")set output length 245\n", "READY", STARTUP_SECONDS, cancel) is None:
            self._kill()
            raise OSError("FriCAS did not start")

    def _exchange(self, text, marker, timeout, cancel):
        process = self._process
        process.stdin.write(f'{text}"{marker}"\n'.encode())
        process.stdin.flush()
        done = re.compile(rb'"' + marker.encode() + rb'"\s*Type: String')
        output = b""
        deadline = time.monotonic() + timeout
        while not done.search(output):
            if cancel is not None and cancel.is_set():
                self._kill()
                raise CalculationCancelled("Calculation cancelled.")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._kill()
                raise TimeoutError("FriCAS did not finish in time.")
            ready, _, _ = select.select([process.stdout], [], [], min(0.05, remaining))
            if ready:
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    self._kill()
                    return None
                output += chunk
        return output.decode(errors="replace")

    def _kill(self):
        process, self._process = self._process, None
        if process is None:
            return
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        with suppress(Exception):
            process.wait(2)
        for stream in (process.stdin, process.stdout):
            with suppress(Exception):
                stream.close()


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise CalculationCancelled("Calculation cancelled.")


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default_session():
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:
            _DEFAULT = FriCASSession()
        return _DEFAULT


def warm_up_fricas():
    """Start FriCAS before the first calculation needs it."""
    if fricas_command() is None:
        return
    with suppress(Exception):
        default_session().evaluate(["1"], timeout=STARTUP_SECONDS)


def stop_fricas():
    if _DEFAULT is not None:
        _DEFAULT.stop()


atexit.register(stop_fricas)
