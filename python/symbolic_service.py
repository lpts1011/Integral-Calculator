"""Reusable isolated symbolic worker; terminate and replace it after a timeout."""

import atexit
import contextlib
import multiprocessing
import threading
import time
from importlib import import_module

_LOCK = threading.Lock()
_PROCESS = None
_CONNECTION = None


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


def _stop():
    global _PROCESS, _CONNECTION
    if _CONNECTION is not None:
        _CONNECTION.close()
    # A process that failed to start has no pid and cannot be joined.
    if _PROCESS is not None and _PROCESS.pid is not None:
        if _PROCESS.is_alive():
            _PROCESS.terminate()
        _PROCESS.join(1)
        if _PROCESS.is_alive():
            _PROCESS.kill()
            _PROCESS.join(1)
    _PROCESS = _CONNECTION = None


def _cancelled():
    # Imported here: the worker process does not need the numerical engine to start.
    from integration_engine import CalculationCancelled

    return CalculationCancelled("Calculation cancelled.")


def run_isolated(function, args, timeout=8, cancel=None, *, deadline=None):
    global _PROCESS, _CONNECTION

    def check_deadline():
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("Calculation budget expired.")

    while not _LOCK.acquire(timeout=0.05):
        check_deadline()
        if cancel is not None and cancel.is_set():
            raise _cancelled()
    try:
        check_deadline()
        if _PROCESS is None or not _PROCESS.is_alive():
            _stop()
            context = multiprocessing.get_context("spawn")
            _CONNECTION, child = context.Pipe()
            _PROCESS = context.Process(target=_serve, args=(child,), daemon=True)
            _PROCESS.start()
            child.close()
            # Initialization has its own bounded allowance, outside the solve budget.
            started = time.monotonic()
            while not _CONNECTION.poll(0.05):
                check_deadline()
                if time.monotonic() - started > 8:
                    raise TimeoutError("Symbolic worker initialization timed out.")
                if cancel is not None and cancel.is_set():
                    raise _cancelled()
            _CONNECTION.recv()
        check_deadline()
        _CONNECTION.send((function, args))
        started = time.monotonic()
        while not _CONNECTION.poll(0.025):
            check_deadline()
            if cancel is not None and cancel.is_set():
                raise _cancelled()
            if time.monotonic() - started > timeout:
                from symbolic_methods import symbolic_timeout_message

                raise TimeoutError(symbolic_timeout_message(timeout))
            if not _PROCESS.is_alive():
                raise RuntimeError("Symbolic worker exited without returning a result.")
        status, value = _CONNECTION.recv()
    except BaseException:
        # A timeout, cancel or broken pipe leaves the worker busy or unusable.
        _stop()
        raise
    finally:
        _LOCK.release()
    if status == "timeout":
        raise TimeoutError(value)
    if status != "ok":
        # The worker caught this error itself and is ready for the next request.
        raise ValueError(value)
    return value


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
