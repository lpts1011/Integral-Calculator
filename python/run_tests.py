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


if __name__ == "__main__":
    raise SystemExit(main())
