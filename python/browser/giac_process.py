"""How the browser runs Giac: compiled to WebAssembly, beside Python in the same worker.

The worker (web/giac.js) connects it here. This module stands in for the desktop's
giac_process, which starts a program.
"""

from collections.abc import Callable

PROGRAM_SECONDS = 4.5
# What the worker answers when Giac ran out of time.
TIMED_OUT = "timed out"

_run: Callable[[str, float], str | None] | None = None


def connect(run) -> None:
    """``run(command, seconds)`` gives Giac's text, TIMED_OUT, or None when it failed."""
    global _run
    _run = run


def giac_available() -> bool:
    return _run is not None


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
