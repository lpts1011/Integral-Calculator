import os
import sys
import unittest

from local_source_paths import prefer_compatible_numpy


def main():
    # Choose a NumPy that works on this platform before any test module loads.
    # The bundled copy only has macOS binaries; a test that imported matplotlib
    # first used to load it on Windows and break every later test.
    prefer_compatible_numpy()
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def exit_now(code):
    """Leave with the test result, skipping Python's shutdown.

    Some tests keep Qt WebEngine pages alive until the end. At shutdown Qt can
    free the web profile before those pages and crash (exit 139 on macOS, 1 on
    Windows) after every test has passed, which failed CI. The results are
    already printed, so flush them and exit directly.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    exit_now(main())
