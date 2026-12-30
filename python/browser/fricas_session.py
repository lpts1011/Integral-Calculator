"""FriCAS in the browser: what fricas_engine and fricas_check ask of it.

FriCAS runs beside Python in the same worker, compiled to WebAssembly (web/fricas/), and
the worker connects it here. It is loaded when it is first needed: a calculation that
needs it before that raises FriCASNotLoaded, and the worker loads it and asks again.
"""

import re
import time
from collections.abc import Callable

BUDGET_SECONDS = 7.0
# What the worker answers when FriCAS ran out of time.
TIMED_OUT = "timed out"
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S)


class FriCASNotLoaded(BaseException):
    """Not an Exception, so that no stage takes it for an integral without an answer.

    ``again`` is for the second call: what need not be tried once more."""

    again: dict | None = None


class FriCASSession:
    """One request at a time; the worker does nothing else meanwhile."""

    def __init__(self, run: Callable[[str, float], str | None]):
        self._run = run
        self._count = 0

    def evaluate(self, lines, timeout=BUDGET_SECONDS, cancel=None):
        """The InputForm text of the last line's value, or None. Raises TimeoutError."""
        end = time.monotonic() + timeout
        # A new name every time: after an integral that fails, an old one would still hold
        # the answer to an earlier integral.
        self._count += 1
        name = f"r{self._count}"
        *setup, last = lines
        text = None
        for line in (*setup, f"{name} := {last};", f"unparse({name}::InputForm)"):
            text = self._run(line, max(0.01, end - time.monotonic()))
            if text == TIMED_OUT:
                raise TimeoutError("FriCAS did not finish in time.")
            if text is None:
                return None
        found = _STRING.search(text)
        answer = "".join(found[1].split()) if found else ""
        return answer if answer not in ("", name) else None


_session: FriCASSession | None = None
_can_load = False


def connect(run) -> None:
    """``run(line, seconds)`` gives what FriCAS prints, TIMED_OUT, or None after an error."""
    global _session
    _session = FriCASSession(run) if run is not None else None


def allow_loading(allowed: bool) -> None:
    """Whether the worker loads FriCAS when a calculation needs it."""
    global _can_load
    _can_load = bool(allowed)


def fricas_command() -> bool | None:
    """Whether there is a FriCAS, as on the desktop: None when there is none."""
    return True if _session is not None or _can_load else None


def default_session() -> FriCASSession:
    if _session is None:
        raise FriCASNotLoaded
    return _session
