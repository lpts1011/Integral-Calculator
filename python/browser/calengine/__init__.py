"""Use NumPy from the Pyodide runtime or the local Python environment."""

from importlib import import_module

from local_source_paths import prefer_compatible_numpy

prefer_compatible_numpy()
_backend = import_module("numpy")

__version__ = _backend.__version__
backend = _backend


def __getattr__(name):
    # Cache each attribute so later lookups skip this hook on numeric hot paths.
    value = getattr(_backend, name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(dir(_backend)))
