"""Reusable isolated symbolic workers; one is terminated and replaced after a timeout."""

import atexit
import contextlib
import multiprocessing
import threading
import time
from importlib import import_module


def _serve(connection):
    connection.send(("ready", None))
    while True:
        try:
            function, args = connection.recv()
        except EOFError:
            break
        try:
            connection.send(("ok", function(*args)))
        except TimeoutError as exc:
            connection.send(("timeout", str(exc)))
        except Exception as exc:
            connection.send(("error", str(exc)))
    connection.close()


def _cancelled():
    # Imported here: the worker process does not need the numerical engine to start.
    from integration_engine import CalculationCancelled

    return CalculationCancelled("Calculation cancelled.")


class Worker:
    """One process that answers one request at a time and is replaced when it gets stuck."""

    def __init__(self):
        self._lock = threading.Lock()
        self._process = None
        self._connection = None

    def stop(self):
        if self._connection is not None:
            self._connection.close()
        process = self._process
        # A process that failed to start has no pid and cannot be joined.
        if process is not None and process.pid is not None:
            if process.is_alive():
                process.terminate()
            process.join(1)
            if process.is_alive():
                process.kill()
                process.join(1)
        self._process = self._connection = None

    def _start(self, cancel, check_deadline):
        self.stop()
        context = multiprocessing.get_context("spawn")
        self._connection, child = context.Pipe()
        self._process = context.Process(target=_serve, args=(child,), daemon=True)
        self._process.start()
        child.close()
        # Initialization has its own bounded allowance, outside the solve budget.
        started = time.monotonic()
        while not self._connection.poll(0.05):
            check_deadline()
            if time.monotonic() - started > 8:
                raise TimeoutError("Symbolic worker initialization timed out.")
            if cancel is not None and cancel.is_set():
                raise _cancelled()
        self._connection.recv()

    def run(self, function, args, timeout=8, cancel=None, *, deadline=None):
        def check_deadline():
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("Calculation budget expired.")

        while not self._lock.acquire(timeout=0.05):
            check_deadline()
            if cancel is not None and cancel.is_set():
                raise _cancelled()
        try:
            check_deadline()
            if self._process is None or not self._process.is_alive():
                self._start(cancel, check_deadline)
            check_deadline()
            self._connection.send((function, args))
            started = time.monotonic()
            while not self._connection.poll(0.025):
                check_deadline()
                if cancel is not None and cancel.is_set():
                    raise _cancelled()
                if time.monotonic() - started > timeout:
                    from symbolic_methods import symbolic_timeout_message

                    raise TimeoutError(symbolic_timeout_message(timeout))
                if not self._process.is_alive():
                    raise RuntimeError("Symbolic worker exited without returning a result.")
            status, value = self._connection.recv()
        except BaseException:
            # A timeout, cancel or broken pipe leaves the worker busy or unusable.
            self.stop()
            raise
        finally:
            self._lock.release()
        if status == "timeout":
            raise TimeoutError(value)
        if status != "ok":
            # The worker caught this error itself and is ready for the next request.
            raise ValueError(value)
        return value


MAIN = Worker()
# The calculator's own rules run here while SymPy is still busy in the main one.
# It starts the first time an integral needs it.
BESIDE = Worker()


def run_isolated(function, args, timeout=8, cancel=None, *, deadline=None):
    return MAIN.run(function, args, timeout, cancel, deadline=deadline)


def _stop():
    MAIN.stop()
    BESIDE.stop()


def _preload(module_names):
    for name in module_names:
        import_module(name)


def warm_up(timeout=8):
    """Start the worker and load the symbolic engine before the first request."""
    # If this fails, the next request starts a fresh worker and reports the failure.
    with contextlib.suppress(Exception):
        # The numerical engine and SciPy check exact results and give fallbacks.
        run_isolated(_preload, (("symbolic_methods", "tab2_logic", "scipy.integrate"),), timeout)


atexit.register(_stop)
