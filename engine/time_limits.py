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


@lru_cache(maxsize=1)
def _watched():
    from solving import Add, Mul, Pow
    from solving.core.basic import Basic
    from solving.integrals import manualintegrate
    from solving.polys import densearith, densebasic, rings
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


@contextmanager
def time_limit(seconds):
    """Leave the block after about ``seconds``; ``reached`` then says that it did."""
    from solving.integrals import manualintegrate

    monitoring = sys.monitoring
    tool, start = monitoring.OPTIMIZER_ID, monitoring.events.PY_START
    limit = SimpleNamespace(reached=False)
    if monitoring.get_tool(tool) is not None:
        yield limit  # Inside another limit, which counts.
        return
    deadline, owner = time.monotonic() + seconds, threading.get_ident()

    def look(_code, _offset, now=time.monotonic):
        # Other threads run the same functions; only this one is timed.
        nonlocal deadline
        if now() > deadline and threading.get_ident() == owner:
            limit.reached = True
            deadline = now() + 0.5  # Again, if something in between has caught it.
            raise OutOfTime

    monitoring.use_tool_id(tool, "time limit")
    monitoring.register_callback(tool, start, look)
    for code in _watched():
        monitoring.set_local_events(tool, code, start)
    try:
        yield limit
    except OutOfTime:
        pass
    finally:
        for code in _watched():
            monitoring.set_local_events(tool, code, 0)
        monitoring.register_callback(tool, start, None)
        monitoring.free_tool_id(tool)
        if limit.reached:
            # Unfinished substeps are marked as loops, which would block them next time.
            manualintegrate._integral_cache.clear()
            manualintegrate._parts_u_cache.clear()


__all__ = ["OutOfTime", "time_limit"]
