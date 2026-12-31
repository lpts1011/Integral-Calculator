"""Run the engine's tests as the browser has it: its own modules before the desktop's.

    python python/browser/run_tests.py [pattern]

These are the tests in browser/tests and those in python/tests that need no Qt and no
second process.
"""

import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = HERE.parent
SHARED = """
    answers_are_proved competition_integrals derivatives divergence exact_points grid_program hard_integrals input_reading
    integral_line integration_reliability lesson_steps line_reader math_editor_syntax
    math_features parser_numeric plot_sampling plot_utils principal_value real_roots
    named_functions result_presenter rubi_teaching solve_api special_points step_functions symbolic_tab2
    variable_names exact_values what_samples_miss
""".split()


def main() -> int:
    # "tests" is the folder here; the shared modules are found under their own names.
    sys.path[:0] = [str(HERE), str(PYTHON), str(PYTHON.parent / "web" / "tests")]
    sys.path.append(str(PYTHON / "tests"))
    if os.environ.get("CI"):
        # The tests are about the answers. A slow computer must not get others.
        import integral_dispatcher

        for name in ("SYMPY_SECONDS", "LESSON_SECONDS", "ANALYSIS_SECONDS"):
            setattr(integral_dispatcher, name, 5 * getattr(integral_dispatcher, name))
    wanted = re.compile(sys.argv[1] if len(sys.argv) > 1 else "")
    own = sorted(path.stem for path in (HERE / "tests").glob("test_*.py"))
    names = [f"tests.{name}" for name in own] + [f"test_{name}" for name in SHARED]
    names = [name for name in names if wanted.search(name)]
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
