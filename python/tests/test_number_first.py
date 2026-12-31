"""Auto shows the numerical value first while it keeps looking for an exact form."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qt_integral_tab
from integration_engine import CalculationCancelled
from PySide6.QtWidgets import QApplication
from qt_integral_tab import IntegralTab
from qt_result_workspace import ResultWorkspace
from result_presenter import build_result_summary

from tests.test_fricas_box import RECORD, run_now
from tests.test_qt_integral_tab import FakeMathEditorPanel


class Deferred:
    """Holds background jobs so a test decides when each one finishes."""

    def __init__(self):
        self.jobs = []

    def __call__(self, _pool, work, on_result=None, on_error=None, on_finished=None):
        self.jobs.append((work, on_result, on_error, on_finished))

    def finish(self, index, *, result=None, error=None, run=False):
        work, on_result, on_error, on_finished = self.jobs[index]
        if run:
            try:
                result = work()
            except Exception as exc:
                error = exc
        if error is None:
            on_result(result)
        elif on_error is not None:
            on_error(error)
        if on_finished is not None:
            on_finished()


class NumberFirstTabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.jobs = Deferred()
        for patcher in (
            patch("qt_integral_tab.run_in_background", self.jobs),
            patch("qt_integral_tab.show_error_dialog", lambda *_args: None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(self.tab.deleteLater)
        self.records, self.shown, self.plots = [], [], []
        self.tab.history_record.connect(self.records.append)
        self.tab.provisional_record.connect(self.shown.append)
        self.tab.plot_requested.connect(lambda *args: self.plots.append(args))

    def start(self, func="sin(x^2)*e^x", lower="0", upper="2*pi"):
        self.tab.function.set_text(func)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)
        self.tab.calculate()

    def final(self):
        """The main job: Auto's result, as if the exact search found nothing."""
        self.jobs.finish(0, run=True)

    def test_stopping_before_a_new_number_preserves_stale_warning(self):
        with patch.object(self.tab, "_start_fricas_check"):
            self.start("x^2", "0", "1")
            self.final()
            self.start("x^3", "0", "1")
            self.tab._stop()
            self.jobs.finish(1, error=CalculationCancelled("Cancelled"))
            self.assertTrue(self.tab._stale)
            self.assertEqual(self.records[-1]["raw"], "1/3")

    def test_the_number_waits_half_a_second(self):
        self.assertEqual(qt_integral_tab.NUMBER_FIRST_DELAY_MS, 500)
        self.start()
        self.assertEqual(self.tab._number_timer.interval(), 500)
        self.assertTrue(self.tab._number_timer.isActive())
        self.assertEqual(len(self.jobs.jobs), 1)  # Only the exact search so far.

    def test_the_number_is_shown_while_the_exact_search_runs(self):
        self.start()
        self.tab._number_timer.timeout.emit()
        self.jobs.finish(1, run=True)
        record = self.shown[-1]
        self.assertTrue(record["exact_pending"])
        self.assertAlmostEqual(record["numeric_value"], 12.8234664195, places=8)
        self.assertEqual(self.records, [])  # Not a history row.
        self.assertEqual(self.plots[-1][:3], ("exp(x)*sin(x**2)", 0.0, 6.283185307179586))
        self.assertEqual(build_result_summary(record)["exact"], {"text_key": "exact_searching"})
        self.assertTrue(self.tab.worker_running)  # Cancel stays available.

    def test_the_final_result_replaces_the_number(self):
        self.start()
        self.tab._number_timer.timeout.emit()
        self.jobs.finish(1, run=True)
        self.final()
        self.assertEqual(len(self.records), 1)
        self.assertNotIn("exact_pending", self.records[-1])

    def test_a_number_arriving_after_the_final_result_is_dropped(self):
        self.start()
        self.tab._number_timer.timeout.emit()
        self.final()
        self.jobs.finish(1, run=True)
        self.assertEqual(self.shown, [])

    def test_a_quick_exact_answer_never_starts_the_number(self):
        self.start("x^2", "0", "1")
        self.final()
        self.assertFalse(self.tab._number_timer.isActive())
        self.tab._number_timer.timeout.emit()  # A late tick changes nothing.
        self.assertEqual(len(self.jobs.jobs), 1)

    def test_cancelling_keeps_the_number_and_ends_the_search(self):
        self.start()
        self.tab._number_timer.timeout.emit()
        self.jobs.finish(1, run=True)
        self.jobs.finish(0, error=CalculationCancelled("Calculation cancelled."))
        self.assertEqual(self.records, [])
        last = self.shown[-1]
        self.assertNotIn("exact_pending", last)
        self.assertAlmostEqual(last["numeric_value"], 12.8234664195, places=8)

    def test_indefinite_and_one_engine_do_not_show_a_number_first(self):
        self.start("x^x", "", "")
        self.assertFalse(self.tab._number_timer.isActive())
        self.final()
        self.tab.set_method("Auto", "rubi")
        self.start()
        self.assertFalse(self.tab._number_timer.isActive())

    def test_numerical_methods_do_not_show_a_number_first(self):
        self.tab.set_method("Simpson")
        self.start()
        self.assertFalse(self.tab._number_timer.isActive())


class NumberFirstWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        patcher = patch("qt_result_workspace.run_in_background", run_now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.workspace = ResultWorkspace()
        self.addCleanup(self.workspace.deleteLater)
        self.addCleanup(self.workspace.steps_view.deleteLater)
        self.workspace._queue_script = lambda _script: None
        self.workspace.steps_view._queue_script = lambda _script: None

    def test_the_number_does_not_use_up_the_fricas_answer(self):
        self.workspace.expect_fricas_answer(1)
        self.workspace.set_fricas_answer(1, {"form": "1/3"})
        provisional = {
            **RECORD,
            "raw": "",
            "raw_type": "unevaluated",
            "calc_id": 1,
            "exact_pending": True,
        }
        self.workspace.set_record(provisional)
        self.assertNotIn("fricas_check", self.workspace.model)
        self.workspace.set_record({**RECORD, "calc_id": 1, "fricas_pending": True})
        self.assertEqual(self.workspace.model["fricas_check"]["state"], "agrees")


class NumberFirstWindowTests(unittest.TestCase):
    def test_the_window_shows_the_number_without_a_history_row(self):
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        from qt_main_window import IntegralCalculatorWindow

        from tests.test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(window.deleteLater)
        record = {**RECORD, "raw_type": "unevaluated", "exact_pending": True}
        window.calculator.provisional_record.emit(record)
        self.assertIs(window.last_record, record)
        self.assertEqual(window.history, [])


if __name__ == "__main__":
    unittest.main()
