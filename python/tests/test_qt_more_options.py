"""More options: one chosen engine, or one numerical method with its step size Δx."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qt_integral_tab
from PySide6.QtWidgets import QApplication
from qt_integral_tab import IntegralTab

from tests.test_qt_integral_tab import FakeMathEditorPanel, run_synchronously


class MoreOptionsTests(unittest.TestCase):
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

    def engine(self, name):
        self.tab.engine_combo.setCurrentIndex(self.tab.engine_combo.findData(name))

    # What is offered.

    def test_it_starts_with_auto_and_closed_options(self):
        self.assertEqual(self.tab.way(), {"method": "Auto", "engine": "auto", "delta": ""})
        self.assertTrue(self.tab.options_panel.isHidden())

    def test_only_what_belongs_to_the_method_is_shown(self):
        tab = self.tab
        for method, engine, step, compare in (
            ("Auto", True, False, "Compare engines"),
            ("Simpson", False, True, "Compare methods"),
            ("Romberg", False, False, "Compare methods"),
        ):
            with self.subTest(method=method):
                tab.set_method(method)
                self.assertEqual(not tab.engine_combo.isHidden(), engine)
                self.assertEqual(not tab.step_edit.isHidden(), step)
                self.assertEqual(not tab.method_formula.isHidden(), not engine)
                self.assertEqual(tab.compare_button.text(), compare)

    def test_engines_name_their_strength_and_grey_out_missing_runtimes(self):
        with (
            patch("giac_engine.giac_available", return_value=False),
            patch("fricas_session.fricas_command", return_value=None),
        ):
            tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(tab.deleteLater)
        combo = tab.engine_combo
        self.assertEqual(
            [combo.itemData(i) for i in range(5)], ["auto", "sympy", "rubi", "fricas", "giac"]
        )
        self.assertEqual(combo.itemText(1), "SymPy · General purpose · steps")
        self.assertEqual(combo.itemText(3), "FriCAS · Not available on this computer")
        self.assertEqual(
            [combo.model().item(i).isEnabled() for i in range(5)], [True, True, True, False, False]
        )
        # A history from another computer may ask for an engine that is not here.
        tab.set_method("Auto", "giac")
        self.assertEqual(tab.selected_engine(), "auto")

    def test_another_way_to_solve_makes_the_result_old(self):
        changes = []
        self.tab.stale_changed.connect(changes.append)
        self.fill("x^2", "0", "1")
        self.tab.calculate()
        self.engine("rubi")
        self.assertEqual(changes[-1:], [True])
        self.engine("auto")
        self.assertEqual(changes[-1:], [False])

    # One engine.

    def test_only_the_chosen_engine_runs(self):
        self.fill("x*exp(x)", "0", "1")
        self.engine("rubi")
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
        self.engine("rubi")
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
        self.engine("sympy")
        with patch("engine_choice.engine_result", return_value=failed):
            self.tab.calculate()
        self.assertIn("(did not pass the numerical check)", self.records[-1]["display"])

    # One numerical method.

    def test_step_size_is_offered_only_to_methods_that_use_it(self):
        combo = self.tab.method_combo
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
                self.assertEqual(not self.tab.step_edit.isHidden(), uses_step)

    def test_the_method_shows_its_formula_and_error_behaviour(self):
        from complex_mode_info import METHOD_INFO

        for method in ("Simpson", "Romberg", "Monte Carlo"):
            with self.subTest(method=method):
                self.tab.method_combo.setCurrentText(method)
                self.assertEqual(self.tab.method_formula.text(), METHOD_INFO[method][0])
                self.assertEqual(self.tab.method_error.text(), METHOD_INFO[method][1])

    def test_the_step_preview_follows_the_step_method_and_limits(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.assertEqual(self.tab.step_preview.text(), "n = 10 subintervals, Δx = 0.1")
        self.assertFalse(self.tab.step_preview.isHidden())
        self.tab.upper.set_text("2")
        self.tab.upper.changed.emit("2")
        self.assertEqual(self.tab.step_preview.text(), "n = 20 subintervals, Δx = 0.1")
        self.tab.method_combo.setCurrentText("Simpson 3/8")
        self.assertEqual(
            self.tab.step_preview.text(),
            "n = 21 subintervals (Simpson 3/8 needs a multiple of 3), Δx = 0.0952381",
        )
        self.tab.step_edit.setText("-1")
        self.assertEqual(self.tab.step_preview.text(), "Step size must be a positive number")
        self.tab.method_combo.setCurrentText("Romberg")
        self.assertTrue(self.tab.step_preview.isHidden())

    def test_the_preview_follows_refill_reset_and_the_function(self):
        # Real editor fields do not report programmatic changes (review finding 2).
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.refill(
            {"func": "x", "lower": "0", "upper": "2", "method": "Trapezoidal", "delta": "0.1"}
        )
        self.assertEqual(self.tab.step_preview.text(), "n = 20 subintervals, Δx = 0.1")
        self.tab.function.set_text("Piecewise((x, x < 1), (x**2, True))")
        self.tab.function.changed.emit("")
        self.assertIn("in 2 pieces", self.tab.step_preview.text())
        self.tab.reset()
        self.assertTrue(self.tab.step_preview.isHidden())

    def test_the_preview_follows_an_example(self):
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.5")
        # What the window's apply_example does.
        self.tab.set_function_text("x^2")
        self.tab.lower.set_text("0")
        self.tab.upper.set_text("3")
        self.tab.set_method("Trapezoidal", delta="0.5")
        self.assertEqual(self.tab.step_preview.text(), "n = 6 subintervals, Δx = 0.5")

    def test_the_step_size_sets_the_number_of_subintervals(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.calculate()
        record = self.records[-1]
        self.assertEqual((record["type"], record["method"]), ("numerical", "Trapezoidal"))
        self.assertEqual(record["diagnostics"]["parameters"]["intervals"], 10)
        self.assertEqual(record["delta"], "0.1")
        self.assertIn("Numerical (Trapezoidal, Δx = 0.1)", record["display"])

    def test_n_counts_every_piece_of_a_split_interval(self):
        self.fill("abs(x)", "-1", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.calculate()
        from result_presenter import build_result_summary

        detail = build_result_summary(self.records[-1])["result"]["detail"]
        self.assertIn("n = 20", detail)

    def test_fixed_rules_send_their_pieces_to_the_graph(self):
        shapes = []
        self.tab.rule_shapes_requested.connect(shapes.append)
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.1")
        self.tab.calculate()
        self.assertEqual(len(shapes[-1].polygons), 10)
        self.tab.method_combo.setCurrentText("Romberg")
        self.tab.calculate()
        self.assertEqual(len(shapes), 1)  # Romberg has no fixed pieces.

    def test_an_empty_step_keeps_the_method_default(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.calculate()
        self.assertEqual(self.records[-1]["diagnostics"]["parameters"]["intervals"], 2000)
        self.assertNotIn("delta", self.records[-1])

    def test_an_adaptive_method_ignores_a_leftover_step(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Trapezoidal")
        self.tab.step_edit.setText("0.5")
        self.tab.method_combo.setCurrentText("Adaptive Gauss-Kronrod")
        self.tab.calculate()
        self.assertNotIn("delta", self.records[-1])

    def test_a_step_that_is_not_positive_is_an_error(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Simpson")
        self.tab.step_edit.setText("-1")
        self.tab.calculate()
        self.assertEqual(self.records, [])
        self.assertIn("Step size (delta) must be positive.", self.errors[-1])

    def test_indefinite_input_is_refused(self):
        self.fill("x^2")
        self.tab.set_method("Simpson")
        self.tab.calculate()
        self.assertEqual(self.records, [])
        self.assertIn("requires both lower and upper limits", self.errors[-1])

    def test_compare_ignores_disabled_step(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Simpson")
        self.tab.step_edit.setText("abc")
        self.tab.method_combo.setCurrentText("Gaussian Quadrature")
        with (
            patch("qt_integral_tab.compare_numerical_methods", return_value=[]) as compare,
            patch.object(IntegralTab, "_show_comparison_dialog"),
        ):
            self.tab.compare_button.click()
        compare.assert_called_once()
        self.assertFalse(self.errors)

    def test_compare_uses_the_step(self):
        self.fill("x^2", "0", "1")
        self.tab.method_combo.setCurrentText("Simpson")
        self.tab.step_edit.setText("0.25")
        with (
            patch("qt_integral_tab.compare_numerical_methods", return_value=[]) as compare,
            patch.object(IntegralTab, "_show_comparison_dialog"),
        ):
            self.tab.compare_button.click()
        self.assertEqual(compare.call_args.args[0].delta, 0.25)

    def comparison_table(self, rows):
        from PySide6.QtWidgets import QTableWidget

        self.tab._show_comparison_dialog(rows)
        dialog = next(iter(self.tab.m_setComparisons))
        self.addCleanup(dialog.close)
        table = dialog.findChild(QTableWidget)
        headers = [table.horizontalHeaderItem(i).text() for i in range(table.columnCount())]
        methods = [table.item(i, 0).text() for i in range(table.rowCount())]
        return headers, methods, table

    def comparison_rows(self):
        def row(method, error, time):
            return {
                "method": method,
                "result": 1.0,
                "error": error,
                "actual_error": error,
                "reference": 1.0,
                "time": time,
                "status": "ok",
            }

        return [row("Trapezoidal", 1e-4, 0.001), row("Simpson", 1e-9, 0.002)]

    def test_the_comparison_is_sorted_and_marked(self):
        headers, methods, table = self.comparison_table(self.comparison_rows())
        self.assertEqual(headers[-1], "Note")
        self.assertEqual(methods, ["Simpson", "Trapezoidal"])
        self.assertEqual(table.item(0, len(headers) - 1).text(), "★ Most accurate")
        self.assertEqual(table.item(1, len(headers) - 1).text(), "⚡ Fastest")

    # Compare engines.

    def test_compare_engines_runs_every_engine_and_shows_the_table(self):
        from PySide6.QtWidgets import QLabel, QTableWidget

        self.fill("x^2", "0", "1")
        report = {
            "rows": [
                {
                    "engine": "sympy",
                    "name": "SymPy",
                    "verdict": "verified",
                    "result": "1/3",
                    "time": 0.1,
                },
                {
                    "engine": "rubi",
                    "name": "Rubi rules",
                    "verdict": "failed",
                    "result": "1/2",
                    "time": 0.2,
                },
                {
                    "engine": "giac",
                    "name": "Giac",
                    "verdict": "unavailable",
                    "result": "",
                    "time": None,
                },
            ],
            "summary": "Only SymPy gave an answer that passed the check.",
            "analysis": None,
        }
        with patch("engine_choice.compare_engines", return_value=report) as compare:
            self.tab.compare_button.click()
        compare.assert_called_once()
        self.assertEqual(compare.call_args.args[0], "exact")
        dialog = next(iter(self.tab.m_setComparisons))
        self.addCleanup(dialog.close)
        table = dialog.findChild(QTableWidget)
        cells = [[table.item(r, c).text() for c in range(4)] for r in range(table.rowCount())]
        self.assertEqual(cells[0], ["SymPy", "1/3", "0.100s", "✓ Passed the numerical check"])
        self.assertIn("Failed the numerical check", cells[1][3])
        self.assertEqual(cells[2][2], "")
        summary = dialog.findChild(QLabel, "engineComparisonSummary")
        self.assertEqual(summary.text(), report["summary"])
        self.assertEqual(self.records, [])

    def test_compare_engines_needs_a_function(self):
        with patch("engine_choice.compare_engines") as compare:
            self.tab.compare_button.click()
        compare.assert_not_called()

    # History.

    def test_refill_brings_back_the_engine_or_the_method_and_step(self):
        # The Rubi rules exist everywhere; Giac is greyed out on Windows.
        self.tab.refill({"func": "x", "lower": "0", "upper": "1", "engine": "rubi"})
        self.assertEqual(self.tab.way(), {"method": "Auto", "engine": "rubi", "delta": ""})
        self.assertFalse(self.tab.options_panel.isHidden())
        self.tab.refill(
            {"func": "x", "lower": "0", "upper": "1", "method": "Simpson", "delta": "0.2"}
        )
        self.assertEqual(self.tab.way(), {"method": "Simpson", "engine": "auto", "delta": "0.2"})

    def test_reset_goes_back_to_auto(self):
        self.tab.set_method("Simpson", delta="0.1")
        self.tab.reset()
        self.assertEqual(self.tab.way(), {"method": "Auto", "engine": "auto", "delta": ""})
        self.assertEqual(self.tab.step_edit.text(), "")
        self.assertTrue(self.tab.options_panel.isHidden())


class EngineTimeTests(unittest.TestCase):
    def test_engines_get_the_auto_time_limit(self):
        self.assertEqual(qt_integral_tab.SYMBOLIC_TIMEOUT_SECONDS, 8)


class WindowOptionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_menu_and_the_button_open_the_same_options(self):
        from qt_main_window import IntegralCalculatorWindow

        window = IntegralCalculatorWindow(panel_factory=FakeMathEditorPanel)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        action, tab = window.options_action, window.calculator
        self.assertIn(action, window.view_menu.actions())
        self.assertNotIn(action, window.toolbar.actions())
        action.trigger()
        self.assertFalse(tab.options_panel.isHidden())
        tab.options_button.click()
        self.assertFalse(action.isChecked())


class RuleOverlayTests(unittest.TestCase):
    """The graph shows the rectangles, trapezoids or curved pieces a fixed rule used."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from complex_mode_info import rule_shapes
        from qt_plot import QtPlotWidget

        self.plot = QtPlotWidget()
        self.addCleanup(self.plot.deleteLater)
        segment = {"lower": 0.0, "upper": 1.0, "diagnostics": {"parameters": {"intervals": 4}}}
        self.shapes = rule_shapes("x**2", "Trapezoidal", [segment])

    def drawn(self, gid):
        artists = [*self.plot.axes.patches, *self.plot.axes.lines, *self.plot.axes.texts]
        return [artist for artist in artists if artist.get_gid() == gid]

    def test_pieces_and_sample_points_are_drawn(self):
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.set_rule_overlay(self.shapes)
        self.assertEqual(len(self.drawn("rule_shape")), 4)
        self.assertEqual(len(self.drawn("rule_points")), 1)

    def test_pieces_survive_a_redraw_and_go_with_a_new_graph(self):
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.set_rule_overlay(self.shapes)
        self.plot._render_plot((0.0, 0.5))  # as after a zoom
        self.assertEqual(len(self.drawn("rule_shape")), 4)
        self.plot.plot_function("x", 0.0, 1.0)
        self.assertEqual(self.drawn("rule_shape"), [])
        self.plot.set_rule_overlay(self.shapes)
        self.plot.clear()
        self.assertEqual(self.drawn("rule_shape"), [])

    def test_too_many_pieces_leave_a_note(self):
        from complex_mode_info import Shapes

        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.set_rule_overlay(Shapes([], ([], []), "n = 2000: too many subintervals to draw"))
        notes = self.drawn("rule_note")
        self.assertEqual(
            [note.get_text() for note in notes], ["n = 2000: too many subintervals to draw"]
        )

    def test_the_window_passes_the_pieces_to_the_graph(self):
        from qt_main_window import IntegralCalculatorWindow

        window = IntegralCalculatorWindow(panel_factory=FakeMathEditorPanel)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.plot_function("x**2", 0.0, 1.0)
        window.calculator.rule_shapes_requested.emit(self.shapes)
        self.assertIs(window.plot_widget._rule_overlay, self.shapes)


if __name__ == "__main__":
    unittest.main()
