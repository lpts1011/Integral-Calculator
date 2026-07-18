"""The FriCAS verification box: computed beside the calculation, shown when ready."""

import os
import statistics
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import calculation  # noqa: E402
import fricas_check  # noqa: E402
import fricas_engine  # noqa: E402
import symbolic_service  # noqa: E402
from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from qt_result_workspace import ResultWorkspace  # noqa: E402

RECORD = {
    "type": "definite",
    "raw": "1/3",
    "raw_type": "exact",
    "numeric_value": 1 / 3,
    "elapsed": 0.1,
    "func": "x^2",
    "resolved_func": "x**2",
    "lower": "0",
    "upper": "1",
}


def run_now(_pool, work, on_result=None, on_error=None, on_finished=None, **_kwargs):
    try:
        value = work()
        if on_result is not None:
            on_result(value)
    except Exception as exc:
        if on_error is not None:
            on_error(exc)
    finally:
        if on_finished is not None:
            on_finished()


class WorkspaceBoxTests(unittest.TestCase):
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
        self.scripts = []
        self.workspace._queue_script = self.scripts.append
        self.workspace.steps_view._queue_script = lambda _script: None
        self.checked = []
        self.workspace.fricas_checked.connect(lambda record, check: self.checked.append(check))

    def record(self, calc_id=1, **extra):
        return {**RECORD, "calc_id": calc_id, "fricas_pending": True, **extra}

    def test_box_shows_checking_then_the_verdict(self):
        self.workspace.expect_fricas_answer(1)
        self.workspace.set_record(self.record())
        self.assertEqual(self.workspace.model["fricas_check"], {"state": "checking"})
        self.assertIn('"fricas_check": {"state": "checking"}', self.scripts[-1])
        self.workspace.set_fricas_answer(1, {"form": "1/3"})
        self.assertEqual(self.workspace.model["fricas_check"]["state"], "agrees")
        self.assertIn('"state": "agrees"', self.scripts[-1])
        self.assertEqual(self.checked[-1]["state"], "agrees")

    def test_answer_before_the_record(self):
        self.workspace.expect_fricas_answer(1)
        self.workspace.set_fricas_answer(1, {"form": "1/3"})
        self.workspace.set_record(self.record())
        self.assertEqual(self.workspace.model["fricas_check"]["state"], "agrees")

    def test_stale_answer_is_dropped(self):
        self.workspace.expect_fricas_answer(2)
        self.workspace.set_record(self.record(calc_id=2))
        self.workspace.set_fricas_answer(1, {"form": "7"})
        self.assertEqual(self.workspace.model["fricas_check"], {"state": "checking"})
        self.assertEqual(self.checked, [])

    def test_old_record_shows_its_saved_verdict_not_checking(self):
        self.workspace.expect_fricas_answer(5)
        old = self.record(calc_id=3, fricas_check={"state": "agrees", "latex": None})
        self.workspace.set_record(old)
        self.assertEqual(self.workspace.model["fricas_check"]["state"], "agrees")
        unfinished = self.record(calc_id=4)
        self.workspace.set_record(unfinished)
        self.assertNotIn("fricas_check", self.workspace.model)

    def test_verified_fricas_value_completes_a_numeric_record(self):
        self.workspace.expect_fricas_answer(4)
        record = self.record(calc_id=4, raw_type="unevaluated", raw="")
        self.workspace.set_record(record)
        self.workspace.set_fricas_answer(4, {"form": "1/3", "number": 1 / 3})
        self.assertEqual(record["raw"], "1/3")
        self.assertEqual(record["exact_source"], "fricas")
        self.assertIn("latex", self.workspace.model["exact"])

    def test_no_box_without_a_pending_check(self):
        self.workspace.set_record(dict(RECORD))
        self.assertNotIn("fricas_check", self.workspace.model)


class FakePanel:
    pass


class TabCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from tests.test_qt_integral_tab import FakeMathEditorPanel, run_synchronously

        self.jobs = []

        def defer(_pool, work, on_result=None, on_error=None, **_kwargs):
            self.jobs.append((work, on_result, on_error))

        for patcher in (
            patch("qt_integral_tab.run_in_background", run_synchronously),
            patch("qt_integral_tab.run_fricas_in_background", defer),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
            patch(
                "fricas_check.definite_answer",
                side_effect=lambda context, cancel=None: {"form": "1/3"},
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        from qt_integral_tab import IntegralTab

        self.tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(self.tab.deleteLater)
        self.records, self.answers, self.started = [], [], []
        self.tab.history_record.connect(self.records.append)
        self.tab.fricas_answer_ready.connect(lambda calc_id, a: self.answers.append((calc_id, a)))
        self.tab.fricas_check_started.connect(self.started.append)

    def fill(self, function, lower="", upper=""):
        self.tab.set_function_text(function)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)

    def run_job(self, index):
        work, on_result, _on_error = self.jobs[index]
        on_result(work())

    def test_main_result_does_not_wait_for_fricas(self):
        self.fill("x^2", "0", "1")
        self.tab.calculate()
        # The record is out while FriCAS's job has not even run.
        self.assertEqual(len(self.records), 1)
        self.assertTrue(self.records[-1]["fricas_pending"])
        self.assertEqual(self.started, [self.records[-1]["calc_id"]])
        self.assertEqual(self.answers, [])
        self.run_job(0)
        self.assertEqual(self.answers, [(self.records[-1]["calc_id"], {"form": "1/3"})])

    def test_new_calculation_cancels_the_old_check(self):
        cancels = []

        def answer(context, cancel=None):
            cancels.append(cancel)
            return {"form": "1/3"}

        with patch("fricas_check.definite_answer", side_effect=answer):
            self.fill("x^2", "0", "1")
            self.tab.calculate()
            first_cancel = self.tab._fricas_cancel
            self.fill("x^3", "0", "1")
            self.tab.calculate()
            self.assertTrue(first_cancel.is_set())
            self.run_job(0)
        self.assertEqual(self.answers, [])

    def test_reset_cancels_the_check(self):
        self.fill("x^2", "0", "1")
        self.tab.calculate()
        cancel = self.tab._fricas_cancel
        self.tab.reset()
        self.assertTrue(cancel.is_set())

    def test_no_job_without_fricas(self):
        with patch("fricas_session.fricas_command", return_value=None):
            self.fill("x^2", "0", "1")
            self.tab.calculate()
        self.assertEqual(self.jobs, [])
        self.assertNotIn("fricas_pending", self.records[-1])

    def test_indefinite_has_no_check(self):
        self.fill("x^2")
        self.tab.calculate()
        self.assertEqual(self.jobs, [])
        self.assertNotIn("fricas_pending", self.records[-1])


class HistoryLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from qt_main_window import IntegralCalculatorWindow

        from tests.test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        self.window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)

    def test_history_gets_the_fricas_line(self):
        first = {**RECORD, "display": "Definite: x^2 = 1/3", "calc_id": 1}
        self.window.add_history(first)
        self.window._note_fricas_check(first, {"state": "agrees", "latex": None})
        self.assertIn("FriCAS agrees", self.window.history[-1]["display"])
        self.assertIn("FriCAS agrees", self.window.history_list.item(0).text())
        self.assertEqual(first["fricas_check"]["state"], "agrees")
        second = {**RECORD, "display": "Definite: x^3 = 1/4", "calc_id": 2}
        self.window.add_history(second)
        self.window._note_fricas_check(first, {"state": "timeout"})
        self.assertNotIn("FriCAS", self.window.history_list.item(1).text())
        self.assertNotIn("did not finish", self.window.history_list.item(0).text())


class PageRenderTests(unittest.TestCase):
    """The real results page shows each verdict in the FriCAS verification row."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, predicate, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if predicate():
                return True
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        return bool(predicate())

    def javascript(self, script):
        out = []
        self.workspace.view.page().runJavaScript(script, 0, out.append)
        self.assertTrue(self.wait(lambda: out))
        return out[0]

    def test_each_state_renders(self):
        self.workspace = ResultWorkspace()
        self.addCleanup(self.workspace.deleteLater)
        self.addCleanup(self.workspace.steps_view.deleteLater)
        self.assertTrue(self.wait(self.workspace.is_ready))
        self.workspace.set_text(
            {
                "fricas_verification": "FriCAS verification",
                "fricas_checking": "Checking with FriCAS…",
                "fricas_agrees": "✓ FriCAS agrees",
                "fricas_found": "FriCAS found an exact value:",
                "fricas_differs": "⚠ FriCAS gives a different value:",
                "fricas_no_form": "FriCAS found no closed form",
                "fricas_timeout": "FriCAS did not finish in time",
            }
        )
        cases = [
            ({"state": "checking"}, "Checking with FriCAS"),
            ({"state": "agrees", "latex": None}, "FriCAS agrees"),
            ({"state": "found", "latex": "\\frac{1}{3}"}, "found an exact value"),
            (
                {
                    "state": "differs",
                    "latex": "\\frac{1}{2}",
                    "fricas_value": "0.5",
                    "shown_value": "0.333333333333",
                },
                "0.333333333333",
            ),
            ({"state": "no_form"}, "no closed form"),
            ({"state": "timeout"}, "did not finish in time"),
        ]
        read = "document.getElementById('fricas-item').hidden ? 'HIDDEN' : document.getElementById('fricas').textContent"
        for check, words in cases:
            with self.subTest(state=check["state"]):
                self.workspace.set_record({**RECORD, "fricas_check": check})
                self.assertTrue(self.wait(lambda words=words: words in self.javascript(read)))
        self.workspace.set_record(dict(RECORD))
        # A null result never reaches the Qt callback, so the page answers with a word.
        self.assertTrue(self.wait(lambda: self.javascript(read) == "HIDDEN"))


@unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
class SpeedTests(unittest.TestCase):
    def test_definite_main_result_is_not_slower(self):
        symbolic_service.warm_up()
        cases = [
            ("x*sin(x)", "0", "pi"),
            ("sqrt(1-x^2)", "0", "1"),
            ("1/(x^2-1)", "2", "3"),
            ("x*log(x)", "1", "e"),
        ]

        def timed(variant, with_fricas):
            times = []
            for text, lower, upper in cases:
                context = calculation.read_context(f"({text})*{variant}", "", lower, upper)
                job = None
                if with_fricas:
                    job = threading.Thread(target=fricas_check.definite_answer, args=(context,))
                    job.start()
                start = time.perf_counter()
                calculation.auto_result("exact", context, timeout=8)
                times.append(time.perf_counter() - start)
                if job is not None:
                    job.join(10)
            return statistics.median(times)

        alone = timed(1, False)
        beside = timed(2, True)
        self.assertLessEqual(beside, alone + 0.2)


if __name__ == "__main__":
    unittest.main()
