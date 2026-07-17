"""How complex-mode results read: the engine named, its check, or why it gave nothing."""

import unittest
from pathlib import Path

from result_presenter import build_result_summary, build_symbolic_steps

from locales import en

PROJECT = Path(__file__).resolve().parents[1]
ENGINE_KEYS = (
    "engine_note",
    "engine_check_failed",
    "engine_check_unavailable",
    "engine_no_form",
    "engine_not_covered",
    "engine_timeout",
    "engine_unavailable",
)


def definite(**extra):
    return {"type": "definite", "raw": "pi/4", "raw_type": "exact", "numeric_value": 0.785, **extra}


class EngineSummaryTests(unittest.TestCase):
    def test_a_checked_answer_names_its_engine(self):
        exact = build_result_summary(definite(engine="fricas", engine_check="passed"))["exact"]
        self.assertEqual((exact["note_key"], exact["engine"]), ("engine_note", "FriCAS"))
        # A green badge: the answer was checked.
        self.assertEqual(exact["note_class"], "ok")

    def test_a_failed_check_is_a_warning(self):
        exact = build_result_summary(definite(engine="giac", engine_check="failed"))["exact"]
        self.assertEqual(exact["note_key"], "engine_check_failed")
        self.assertEqual((exact["engine"], exact["note_class"]), ("Giac (KhiCAS)", "warning"))
        self.assertIn("latex", exact)

    def test_a_complicated_value_keeps_its_warning(self):
        # Review finding 2: the exact box falls back to text for special functions.
        record = definite(raw="sqrt(pi)*erf(1)", engine="fricas", engine_check="failed")
        exact = build_result_summary(record)["exact"]
        self.assertEqual(exact.get("text_key"), "exact_too_complex")
        self.assertEqual(exact["note_class"], "warning")

    def test_an_unchecked_answer_says_so(self):
        exact = build_result_summary(definite(engine="sympy", engine_check="unchecked"))["exact"]
        self.assertEqual(exact["note_key"], "engine_check_unavailable")
        self.assertNotIn("note_class", exact)

    def test_no_answer_says_why_in_both_boxes(self):
        record = {
            "type": "definite",
            "raw": "",
            "raw_type": "unevaluated",
            "numeric_value": None,
            "engine": "rubi",
            "engine_failure": "not_covered",
        }
        summary = build_result_summary(record)
        wanted = {"text_key": "engine_not_covered", "engine": "Rubi rules"}
        self.assertEqual(summary["exact"], wanted)
        self.assertEqual(summary["result"], wanted)
        self.assertEqual(summary["steps_state"], "hidden")

    def test_fricas_and_giac_answers_get_their_steps_like_auto(self):
        record = {"type": "indefinite", "raw": "x**3/3", "raw_type": "exact"}
        for engine in ("fricas", "giac"):
            with self.subTest(engine=engine):
                self.assertEqual(
                    build_symbolic_steps({**record, "engine": engine, "engine_check": "passed"}),
                    build_symbolic_steps({**record, "exact_source": engine}),
                )


class NumericalDetailTests(unittest.TestCase):
    def record(self, parameters):
        return {
            "type": "numerical",
            "mode": "complex",
            "raw": 0.5,
            "method": "Trapezoidal",
            "diagnostics": {
                "method": "Trapezoidal",
                "status": "converged",
                "evaluations": 41,
                "error_kind": "estimated_absolute_error",
                "parameters": parameters,
            },
        }

    def test_fixed_rules_show_n_and_the_step(self):
        detail = build_result_summary(self.record({"intervals": 40, "step": 0.025}))["result"][
            "detail"
        ]
        self.assertIn("n = 40", detail)
        self.assertIn("Δx = 0.025", detail)

    def test_monte_carlo_shows_its_samples(self):
        detail = build_result_summary(self.record({"samples": 4000, "strata": 63, "seed": 1}))[
            "result"
        ]["detail"]
        self.assertIn("4000 samples", detail)


class EngineTextTests(unittest.TestCase):
    def test_every_engine_message_has_english_text(self):
        for key in ENGINE_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, en.UI)
        self.assertEqual(en.UI["engine_no_form"], "{engine} found no closed form")
        self.assertEqual(en.UI["engine_not_covered"], "The Rubi rules do not cover this integral")

    def test_the_results_page_receives_and_fills_the_engine_messages(self):
        workspace = (PROJECT / "qt_result_workspace.py").read_text(encoding="utf-8")
        page = (PROJECT / "math_editor" / "resources" / "results.html").read_text(encoding="utf-8")
        for key in ENGINE_KEYS:
            with self.subTest(key=key):
                self.assertIn(f'"{key}"', workspace)
        self.assertIn("replace('{engine}'", page)
        self.assertIn(".step-detail.warning", page)


if __name__ == "__main__":
    unittest.main()


class PageNoteTests(unittest.TestCase):
    """The real results page shows the engine note under a text value too (finding 2)."""

    @classmethod
    def setUpClass(cls):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def wait(self, predicate, seconds=15):
        import time

        from PySide6.QtCore import QEventLoop

        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if predicate():
                return True
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        return bool(predicate())

    def javascript(self, workspace, script):
        out = []
        workspace.view.page().runJavaScript(script, 0, out.append)
        self.assertTrue(self.wait(lambda: out))
        return out[0]

    def test_failed_check_warning_under_a_text_value(self):
        from qt_result_workspace import ResultWorkspace

        workspace = ResultWorkspace()
        self.addCleanup(workspace.deleteLater)
        self.addCleanup(workspace.steps_view.deleteLater)
        self.assertTrue(self.wait(workspace.is_ready))
        workspace.set_text(en.UI)
        workspace.set_record(
            definite(raw="sqrt(pi)*erf(1)", engine="fricas", engine_check="failed")
        )
        read = "(document.querySelector('#exact .step-detail.warning') || {}).textContent || ''"
        self.assertTrue(
            self.wait(lambda: "did not pass" in self.javascript(workspace, read)),
            self.javascript(workspace, "document.getElementById('exact').textContent"),
        )
        self.assertIn("FriCAS", self.javascript(workspace, read))


if __name__ == "__main__":
    unittest.main()


class DivergentNoteTests(unittest.TestCase):
    def test_a_divergent_answer_names_its_engine_plainly(self):
        record = {
            "type": "improper",
            "raw": "",
            "raw_type": "divergent",
            "numeric_value": None,
            "engine": "fricas",
            "engine_check": "unchecked",
        }
        summary = build_result_summary(record)
        self.assertEqual(summary["exact"]["note_key"], "engine_divergent")
        self.assertEqual(summary["result"], {"text_key": "divergent"})
        self.assertEqual(en.UI["engine_divergent"], "{engine} finds that the integral diverges.")
        workspace = (PROJECT / "qt_result_workspace.py").read_text(encoding="utf-8")
        self.assertIn('"engine_divergent"', workspace)


class BadgeTextTests(unittest.TestCase):
    def test_badges_say_who_answered_and_whether_it_was_checked(self):
        self.assertEqual(en.UI["engine_note"], "✓ {engine} · checked numerically")
        self.assertEqual(
            en.UI["engine_check_unavailable"], "{engine} · no numerical value to check against"
        )
        page = (PROJECT / "math_editor" / "resources" / "results.html").read_text(encoding="utf-8")
        self.assertIn(".step-detail.ok", page)
