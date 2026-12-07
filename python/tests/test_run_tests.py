import unittest
from unittest.mock import patch

import run_tests


class RunTestsOrderTests(unittest.TestCase):
    """The Windows build broke from v7.0 to v7.4 because of import order.

    A test module that imports matplotlib first loaded NumPy before anything had
    chosen the installed NumPy over the bundled macOS-only copy. The runner now
    makes that choice before it imports any test module.
    """

    def test_numpy_choice_is_made_before_any_test_module_loads(self):
        calls = []
        with (
            patch.object(run_tests, "prefer_compatible_numpy", lambda: calls.append("numpy")),
            patch.object(
                run_tests.unittest.defaultTestLoader,
                "discover",
                lambda *_args, **_kwargs: calls.append("discover") or unittest.TestSuite(),
            ),
            patch.object(run_tests.unittest, "TextTestRunner") as runner,
        ):
            runner.return_value.run.return_value.wasSuccessful.return_value = True
            self.assertEqual(run_tests.main(), 0)
        self.assertEqual(calls, ["numpy", "discover"])

    def test_exit_skips_shutdown_and_keeps_the_result(self):
        # Qt WebEngine can crash while Python shuts down, after the tests pass.
        with patch.object(run_tests.os, "_exit") as exit_now:
            run_tests.exit_now(1)
        exit_now.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
