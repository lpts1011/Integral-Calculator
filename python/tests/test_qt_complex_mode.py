"""Complex mode: a Symbolic tab that runs one chosen engine and a Numerical tab with Δx."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qt_integral_tab
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from qt_integral_tab import AUTO_METHOD, IntegralTab

from tests.test_qt_integral_tab import FakeMathEditorPanel, run_synchronously


class ComplexModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.errors = []
        for patcher in (
            patch("qt_integral_tab.run_in_background", run_synchronously),
            patch(
                "qt_integral_tab.show_error_dialog",
                lambda _parent, _title, message: self.errors.append(message),
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(self.tab.deleteLater)
        self.records = []
        self.plots = []
        self.tab.history_record.connect(self.records.append)
        self.tab.plot_requested.connect(lambda *args: self.plots.append(args))

    def fill(self, func, lower="", upper=""):
        self.tab.function.set_text(func)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)

    def complex(self, tab_index=0):
        self.tab.set_mode("complex")
        self.tab.mode_tabs.setCurrentIndex(tab_index)

    # The two modes.

    def test_simple_mode_is_the_default_and_unchanged(self):
        self.assertEqual(self.tab.mode(), "simple")
        self.assertTrue(self.tab.mode_tabs.isHidden())
        self.assertFalse(self.tab.options_button.isHidden())

    def test_complex_mode_replaces_the_options_with_two_tabs(self):
        self.tab.options_button.setChecked(True)
        self.complex()
        self.assertFalse(self.tab.mode_tabs.isHidden())
        self.assertTrue(self.tab.options_button.isHidden())
        self.assertTrue(self.tab.options_panel.isHidden())
        self.assertEqual(
            [self.tab.mode_tabs.tabText(i) for i in range(2)], ["Symbolic", "Numerical"]
        )
        self.tab.set_mode("simple")
        self.assertTrue(self.tab.mode_tabs.isHidden())
        # The Options row comes back as it was left.
        self.assertFalse(self.tab.options_panel.isHidden())

    # Symbolic tab.

    def test_engine_list_greys_out_engines_without_a_runtime(self):
        with (
            patch("giac_engine.giac_available", return_value=False),
            patch("fricas_session.fricas_command", return_value=None),
        ):
            tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(tab.deleteLater)
        combo = tab.engine_combo
        names = [combo.itemText(i) for i in range(combo.count())]
        self.assertEqual(names, ["SymPy", "Rubi rules", "FriCAS", "Giac (KhiCAS)"])
        model = combo.model()
        enabled = [model.item(i).isEnabled() for i in range(combo.count())]
        self.assertEqual(enabled, [True, True, False, False])
        self.assertEqual(
            combo.itemData(2, Qt.ItemDataRole.ToolTipRole), "Not available on this computer"
        )

    def test_symbolic_tab_runs_only_the_chosen_engine(self):
        self.fill("x*exp(x)", "0", "1")
        self.complex()
        self.tab.engine_combo.setCurrentIndex(1)  # Rubi rules
        with (
            patch("calculation.auto_result") as auto,
            patch("fricas_check.definite_answer") as fricas_box,
        ):
            self.tab.calculate()
        auto.assert_not_called()
        fricas_box.assert_not_called()
        record = self.records[-1]
        self.assertEqual((record["engine"], record["engine_check"]), ("rubi", "passed"))
        self.assertNotIn("fricas_pending", record)
        self.assertIn("Definite [Rubi rules]:", record["display"])
        self.assertEqual(self.plots[-1][:3], ("x*exp(x)", 0.0, 1.0))
        self.assertEqual(self.tab.method_text(), "Rubi rules")

    def test_an_engine_without_an_answer_says_so_in_history(self):
        self.fill("x^x")
        self.complex()
        self.tab.engine_combo.setCurrentIndex(1)
        self.tab.calculate()
        record = self.records[-1]
        self.assertEqual(record["engine_failure"], "not_covered")
        self.assertIn("The Rubi rules do not cover this integral", record["display"])

    def test_a_failed_check_is_marked_in_history(self):
        failed = {
            "kind": "definite",
            "lower_text": "0",
            "upper_text": "1",
            "display_str": "2",
            "raw_result": "2",
            "raw_type": "exact",
            "numeric_value": 2.0,
            "numeric_err": None,
            "engine": "sympy",
            "engine_check": "failed",
        }
        self.fill("1/(1+x^2)", "0", "1")
        self.complex()
        with patch("engine_choice.engine_result", return_value=failed):
            self.tab.calculate()
        self.assertIn("(did not pass the numerical check)", self.records[-1]["display"])

    # Numerical tab.

    def test_step_size_is_offered_only_to_methods_that_use_it(self):
        self.complex(1)
        combo = self.tab.numerical_combo
        for method, uses_step in (
            ("Trapezoidal", True),
            ("Simpson", True),
            ("Rectangle", True),
            ("Simpson 3/8", True),
            ("Monte Carlo", True),
            ("Adaptive Gauss-Kronrod", False),
            ("Romberg", False),
            ("Gaussian Quadrature", False),
            ("Adaptive Simpson", False),
            ("Oscillatory Quadrature", False),
        ):
            with self.subTest(method=method):
                combo.setCurrentText(method)
                self.assertEqual(self.tab.step_edit.isEnabled(), uses_step)
                self.assertEqual(self.tab.step_note.isHidden(), uses_step)
        self.assertEqual(self.tab.step_note.text(), "This method chooses its own steps")

    def test_the_step_size_sets_the_number_of_subintervals(self):
        self.fill("x^2", "0", "1")
        self.complex(1)
        self.tab.numerical_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.calculate()
        record = self.records[-1]
        self.assertEqual((record["type"], record["method"]), ("numerical", "Trapezoidal"))
        self.assertEqual(record["diagnostics"]["parameters"]["intervals"], 10)
        self.assertEqual(record["delta"], "0.1")
        self.assertIn("Numerical (Trapezoidal, Δx = 0.1)", record["display"])

    def test_simple_mode_numerical_detail_is_unchanged(self):
        self.fill("x^2", "0", "1")
        self.tab.set_method("Trapezoidal")
        self.tab.calculate()
        from result_presenter import build_result_summary

        detail = build_result_summary(self.records[-1])["result"]["detail"]
        self.assertNotIn("n =", detail)

    def test_n_counts_every_piece_of_a_split_interval(self):
        self.fill("abs(x)", "-1", "1")
        self.complex(1)
        self.tab.numerical_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.calculate()
        from result_presenter import build_result_summary

        detail = build_result_summary(self.records[-1])["result"]["detail"]
        self.assertIn("n = 20", detail)

    def test_an_empty_step_keeps_the_method_default(self):
        self.fill("x^2", "0", "1")
        self.complex(1)
        self.tab.numerical_combo.setCurrentText("Trapezoidal")
        self.tab.calculate()
        self.assertEqual(self.records[-1]["diagnostics"]["parameters"]["intervals"], 2000)
        self.assertNotIn("delta", self.records[-1])

    def test_an_adaptive_method_ignores_a_leftover_step(self):
        self.fill("x^2", "0", "1")
        self.complex(1)
        self.tab.numerical_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.5")
        self.tab.numerical_combo.setCurrentText("Adaptive Gauss-Kronrod")
        self.tab.calculate()
        self.assertNotIn("delta", self.records[-1])

    def test_a_step_that_is_not_positive_is_an_error(self):
        self.fill("x^2", "0", "1")
        self.complex(1)
        self.tab.numerical_combo.setCurrentText("Simpson")
        self.tab.step_edit.setText("-1")
        self.tab.calculate()
        self.assertEqual(self.records, [])
        self.assertIn("Step size (delta) must be positive.", self.errors[-1])

    def test_indefinite_input_is_refused(self):
        self.fill("x^2")
        self.complex(1)
        self.tab.calculate()
        self.assertEqual(self.records, [])
        self.assertIn("requires both lower and upper limits", self.errors[-1])

    def test_compare_uses_the_step(self):
        self.fill("x^2", "0", "1")
        self.complex(1)
        self.tab.step_edit.setText("0.25")
        with (
            patch("qt_integral_tab.compare_numerical_methods", return_value=[]) as compare,
            patch.object(IntegralTab, "_show_comparison_dialog"),
        ):
            self.tab.complex_compare_button.click()
        self.assertEqual(compare.call_args.args[0].delta, 0.25)

    # History.

    def test_refill_brings_back_the_engine_or_the_method_and_step(self):
        self.complex()
        # The Rubi rules exist everywhere; Giac is greyed out on Windows.
        self.tab.refill({"func": "x", "lower": "0", "upper": "1", "engine": "rubi"})
        self.assertEqual(self.tab.mode_tabs.currentIndex(), 0)
        self.assertEqual(self.tab.selected_engine(), "rubi")
        self.tab.refill(
            {"func": "x", "lower": "0", "upper": "1", "method": "Simpson", "delta": "0.2"}
        )
        self.assertEqual(self.tab.mode_tabs.currentIndex(), 1)
        self.assertEqual(self.tab.numerical_combo.currentText(), "Simpson")
        self.assertEqual(self.tab.step_edit.text(), "0.2")

    def test_simple_mode_refill_ignores_the_engine(self):
        self.tab.refill({"func": "x", "lower": "0", "upper": "1", "engine": "giac"})
        self.assertEqual(self.tab.selected_method(), AUTO_METHOD)

    def test_reset_clears_the_step(self):
        self.complex(1)
        self.tab.step_edit.setText("0.1")
        self.tab.reset()
        self.assertEqual(self.tab.step_edit.text(), "")
        self.assertEqual(self.tab.mode(), "complex")


class EngineTimeTests(unittest.TestCase):
    def test_engines_get_the_auto_time_limit(self):
        self.assertEqual(qt_integral_tab.SYMBOLIC_TIMEOUT_SECONDS, 8)


if __name__ == "__main__":
    unittest.main()


class WindowModeTests(unittest.TestCase):
    """The Simple/Complex switch sits in the View menu and on the toolbar, and is remembered."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import tempfile

        from PySide6.QtCore import QSettings

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings_path = os.path.join(folder.name, "settings.ini")
        self.settings = QSettings(self.settings_path, QSettings.Format.IniFormat)

    def window(self, settings=None):
        from qt_main_window import IntegralCalculatorWindow

        window = IntegralCalculatorWindow(panel_factory=FakeMathEditorPanel, settings=settings)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_switch_is_in_the_view_menu_and_on_the_toolbar(self):
        window = self.window(self.settings)
        action = window.mode_action
        self.assertIn(action, window.view_menu.actions())
        self.assertIn(action, window.toolbar.actions())
        self.assertEqual(action.text(), "Complex Mode")
        self.assertTrue(action.isCheckable())
        self.assertFalse(action.isChecked())
        self.assertEqual(window.calculator.mode(), "simple")

    def test_switching_changes_the_calculator_and_is_remembered(self):
        window = self.window(self.settings)
        window.mode_action.trigger()
        self.assertEqual(window.calculator.mode(), "complex")
        self.settings.sync()
        again = self.window(self.settings)
        self.assertTrue(again.mode_action.isChecked())
        self.assertEqual(again.calculator.mode(), "complex")
        again.mode_action.trigger()
        self.assertEqual(self.settings.value("mode"), "simple")

    def test_without_settings_the_window_starts_simple_and_stores_nothing(self):
        window = self.window()
        window.mode_action.trigger()
        self.assertEqual(window.calculator.mode(), "complex")
        self.assertFalse(os.path.exists(self.settings_path))

    def test_the_app_remembers_the_mode_in_its_own_settings(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[1] / "qt_app.py").read_text(encoding="utf-8")
        self.assertIn('QSettings("Peichi Li", "Integral Calculator")', source)
        self.assertIn("settings=", source)
