"""A time limit for work that has none of its own, inside one process.

In the browser, and for the steps in the desktop app, there is no second process or
signal to stop SymPy. Python's monitoring calls
back when chosen functions start; these are the ones SymPy cannot do any algebra
without, so the clock is read often and ordinary work is hardly slower.
"""

from __future__ import annotations

import sys
import threading
import time
from contextlib import contextmanager
from functools import lru_cache
from types import SimpleNamespace


class OutOfTime(BaseException):
    """Not an Exception, so that no "try the next method" in between catches it."""

    limit = None  # Which of the running limits it belongs to.


@lru_cache(maxsize=1)
def _watched():
    from solving import Add, Mul, Pow
    from solving.core.basic import Basic
    from solving.integrals import manualintegrate
    from solving.ntheory.generate import nextprime
    from solving.polys import densearith, densebasic, galoistools, rings
    from solving.polys.matrices import _dfm, ddm, dense, sdm  # noqa: F401

    element = rings.PolyElement
    found = [
        Add.flatten,
        Mul.flatten,
        Pow.__new__,
        Basic.__eq__,
        Basic.xreplace,
        manualintegrate.integral_steps,
        dense.ddm_irref,
        dense.ddm_irref_den,
        sdm.sdm_irref,
        galoistools.gf_rem,
        galoistools.gf_mul,
        nextprime,  # Factoring with a coefficient of 10^10000 tries one prime after another.
    ]
    found += [getattr(element, name) for name in ("__add__", "__sub__", "__mul__", "__eq__")]
    found += [
        getattr(module, name)
        for module in (densearith, densebasic)
        for name in ("dmp_mul", "dup_mul", "dmp_add", "dup_add", "dmp_sub", "dup_sub", "dup_strip")
        if hasattr(module, name)
    ]
    codes = []
    for function in found:
        function = getattr(function, "__func__", function)
        function = getattr(function, "__wrapped__", function)
        if hasattr(function, "__code__"):
            codes.append(function.__code__)
    return tuple(dict.fromkeys(codes))


# The limits that run now, by thread, the outermost first: [deadline, limit].
_running: dict[int, list] = {}
_lock = threading.Lock()


def _look(_code, _offset, now=time.monotonic, thread=threading.get_ident):
    entries = _running.get(thread())
    if not entries:
        return
    moment = now()
    for entry in entries:
        if moment > entry[0]:
            entry[1].reached = True
            entry[0] = moment + 0.5  # Again, if something in between has caught it.
            error = OutOfTime()
            error.limit = entry[1]
            raise error


def _watch(on: bool):
    """Python calls _look while any thread has a limit."""
    monitoring = sys.monitoring
    tool, start = monitoring.OPTIMIZER_ID, monitoring.events.PY_START
    if on:
        monitoring.use_tool_id(tool, "time limit")
        monitoring.register_callback(tool, start, _look)
    for code in _watched():
        monitoring.set_local_events(tool, code, start if on else 0)
    if not on:
        monitoring.register_callback(tool, start, None)
        monitoring.free_tool_id(tool)


@contextmanager
def time_limit(seconds, *, nested=False):
    """Leave the block after about ``seconds``; ``reached`` then says that it did.

    Inside another limit of the same thread only that one counts, unless this one is
    ``nested``: then the block ends at its own time too, and what surrounds it goes on."""
    from solving.integrals import manualintegrate

    limit = SimpleNamespace(reached=False)
    thread = threading.get_ident()
    if _running.get(thread) and not nested:
        yield limit
        return
    with _lock:
        if not _running:
            _watch(True)
        _running.setdefault(thread, []).append([time.monotonic() + seconds, limit])
    try:
        yield limit
    except OutOfTime as error:
        if error.limit not in (limit, None):
            raise
    finally:
        with _lock:
            _running[thread].pop()
            if not _running[thread]:
                del _running[thread]
            if not _running:
                _watch(False)
        if limit.reached:
            # Unfinished substeps are marked as loops, which would block them next time.
            manualintegrate._integral_cache.clear()
            manualintegrate._parts_u_cache.clear()


__all__ = ["OutOfTime", "time_limit"]
