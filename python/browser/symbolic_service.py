"""Symbolic work in the browser, which has no second process: it runs here, within a limit.

This module stands in for the desktop's symbolic_service, whose workers are processes. A
limit inside another one does not count (see time_limits), and None means no limit: the
page ends a calculation that takes too long by replacing its worker.
"""

import time

from time_limits import time_limit


class Worker:
    """What the desktop does in a process of its own, done at once."""

    def run(self, function, args, timeout=8, cancel=None, *, deadline=None):
        from integration_engine import check_cancelled

        check_cancelled(cancel)
        limits = [timeout, None if deadline is None else deadline - time.monotonic()]
        limits = [seconds for seconds in limits if seconds is not None]
        if not limits:
            return function(*args)
        if min(limits) <= 0:
            raise TimeoutError("Calculation budget expired.")
        with time_limit(min(limits)):
            return function(*args)
        from symbolic_methods import symbolic_timeout_message

        raise TimeoutError(symbolic_timeout_message(timeout))


MAIN = BESIDE = Worker()


def run_isolated(function, args, timeout=8, cancel=None, *, deadline=None):
    return MAIN.run(function, args, timeout, cancel, deadline=deadline)


def warm_up(timeout=8):
    """Nothing to start."""
