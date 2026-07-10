import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from qt_result_workspace import ResultWorkspace

RECORD = {
    "type": "definite",
    "raw": "1/3",
    "raw_type": "exact",
    "numeric_value": 1 / 3,
    "elapsed": 0.125,
    "func": "x^2",
    "resolved_func": "x^2",
    "lower": "0",
    "upper": "1",
}


def run_later(_pool, work, on_result=None, on_error=None, **_kwargs):
    """Hold the background job so the test decides when the steps arrive."""
    run_later.pending = lambda: on_result(work()) if on_result else None


class ResultRenderTests(unittest.TestCase):
    """Each calculation used to send the whole result to both pages twice."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        patcher = patch("qt_result_workspace.run_in_background", run_later)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.workspace = ResultWorkspace()
        self.addCleanup(self.workspace.deleteLater)
        self.addCleanup(self.workspace.steps_view.deleteLater)
        self.summary_scripts = []
        self.steps_scripts = []
        self.workspace._queue_script = self.summary_scripts.append
        self.workspace.steps_view._queue_script = self.steps_scripts.append

    def test_steps_arriving_update_only_the_steps_page(self):
        self.workspace.set_record(RECORD)
        self.assertEqual((len(self.summary_scripts), len(self.steps_scripts)), (1, 1))
        self.assertIn('"steps_state": "loading"', self.steps_scripts[-1])

        run_later.pending()
        self.assertEqual(self.workspace.model["steps_state"], "available")
        # The summary does not show the steps, so it is not sent again.
        self.assertEqual(len(self.summary_scripts), 1)
        self.assertEqual(len(self.steps_scripts), 2)
        self.assertIn('"steps_state": "available"', self.steps_scripts[-1])

    def test_a_late_page_load_still_fits_the_summary(self):
        fits = []
        self.workspace._schedule_fit = lambda: fits.append(True)
        self.workspace._pending_script = "window.x = 1;"
        self.workspace._load_finished(True)
        self.assertTrue(fits)
        fits.clear()
        self.workspace._load_finished(False)
        self.assertEqual(fits, [])

    def test_set_text_still_updates_both_pages(self):
        self.workspace.set_record(RECORD)
        run_later.pending()
        self.workspace.set_text({"exact_result": "Exact Answer"})
        self.assertEqual(len(self.summary_scripts), 2)
        self.assertIn("Exact Answer", self.summary_scripts[-1])
        self.assertIn("Exact Answer", self.steps_scripts[-1])


if __name__ == "__main__":
    unittest.main()
