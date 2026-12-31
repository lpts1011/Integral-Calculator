import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from error_utils import friendly_error_message, translate_message
from i18n import ui_text
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget


class FakeField(QObject):
    changed = Signal(str)
    submitted = Signal()

    def __init__(self, parent, field_id, role, initial=""):
        super().__init__(parent)
        self.field_id = field_id
        self.role = role
        self._text = str(initial)

    def get_text(self):
        return self._text

    def set_text(self, value):
        self._text = str(value)

    def clear(self):
        self.set_text("")


class FakeMathEditorPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.fields = {}
        self.field_specs = []
        self.labels = {}
        self.insertions = []
        self.commands = []

    def create_field(self, field_id, role, initial="", label=None, slot=None):
        field = FakeField(self, field_id, role, initial)
        self.fields[field_id] = field
        self.field_specs.append((field_id, label, slot))
        return field

    def set_field_label(self, field_id, label):
        self.labels[field_id] = label

    def set_theme(self, name):
        pass

    def insert_latex(self, latex, field_id=None):
        self.insertions.append(latex)

    def dispatch_active_command(self, command):
        self.commands.append(command)


def run_synchronously(pool, callable, on_result=None, on_error=None, on_finished=None):
    try:
        result = callable()
        if on_result is not None:
            on_result(result)
    except Exception as exc:
        if on_error is not None:
            on_error(exc)
    finally:
        if on_finished is not None:
            on_finished()


from qt_integral_tab import AUTO_METHOD, IntegralTab  # noqa: E402


class IntegralTabTests(unittest.TestCase):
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
        self.cleared = []
        self.tab.history_record.connect(self.records.append)
        self.tab.plot_requested.connect(lambda *args: self.plots.append(args))
        self.tab.plot_clear_requested.connect(lambda: self.cleared.append(True))

    def test_calculator_takes_only_the_height_its_content_needs(self):
        # A stretch here once left a blank band between the buttons and the
        # results; the window places spare height under the results instead.
        layout = self.tab.layout()
        spacers = [
            index
            for index in range(layout.count())
            if layout.itemAt(index).spacerItem() is not None
        ]
        self.assertEqual(spacers, [])
        self.assertEqual(self.tab.sizePolicy().verticalPolicy(), QSizePolicy.Policy.Maximum)

    def test_editor_fits_the_height_it_reports(self):
        class ReportingPanel(FakeMathEditorPanel):
            content_height_changed = Signal(int)

        tab = IntegralTab(panel_factory=ReportingPanel)
        self.addCleanup(tab.deleteLater)
        tab.math_panel.content_height_changed.emit(200)
        self.assertEqual(tab.math_panel.minimumHeight(), 210)
        self.assertEqual(tab.math_panel.maximumHeight(), 210)
        tab.math_panel.content_height_changed.emit(20)
        self.assertEqual(tab.math_panel.maximumHeight(), 140)

    def fill(self, function, lower="", upper="", parameters=""):
        self.tab.set_function_text(function)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)
        self.tab.set_parameter_text(parameters)

    def exact(self, module_function):
        """Run symbolic work in-process so tests do not start worker processes."""
        import symbolic_methods

        real = getattr(symbolic_methods, module_function)
        return patch(
            f"calculation.{module_function}",
            side_effect=lambda func, lower, upper, **_kwargs: real(func, lower, upper, timeout=0),
        )

    def test_one_screen_has_four_live_fields_in_layout_order(self):
        self.assertEqual(
            self.tab.math_panel.field_specs,
            [
                ("upper", "Upper limit:", "upper-bound"),
                ("lower", "Lower limit:", "lower-bound"),
                ("function", "Enter target function:", "integrand"),
                ("variable", "Integrate over this letter (x if empty)", "variable"),
                ("parameters", "Parameters:", "parameters"),
            ],
        )
        self.assertGreaterEqual(self.tab.math_panel.minimumHeight(), 150)

    def test_the_letter_after_d_can_be_changed(self):
        records, plots = [], []
        self.tab.history_record.connect(records.append)
        self.tab.plot_requested.connect(lambda *request: plots.append(request))
        self.assertEqual(self.tab.variable.get_text(), "x")
        self.fill("x*t^2", "0", "1", "x=3")
        self.tab.set_variable_text("t")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        record = records[-1]
        self.assertEqual((record["raw"], record["variable"]), ("1", "t"))
        self.assertIn("x*t^2", record["display"])
        self.assertIn(" dt ", record["display"])
        # The graph is computed in x; the window names its axis t.
        self.assertEqual(plots[-1][0].replace(" ", ""), "3*x**2")
        self.tab.reset()
        self.assertEqual(self.tab.variable.get_text(), "x")
        self.tab.refill(record)
        shown = [field.get_text() for field in (self.tab.function, self.tab.variable)]
        self.assertEqual(shown, ["x*t^2", "t"])
        self.assertEqual(self.tab.parameters.get_text(), "x=3")

    def test_other_letters_become_parameters_when_the_variable_changes(self):
        self.fill("a*x*t", "0", "1", "")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=1, t=1")
        self.tab.set_variable_text("t")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=1, x=1")
        self.assertEqual(self.tab.numeric_parameters("a=1, x=2"), {"a": 1.0, "x": 2.0})

    def test_a_letter_that_cannot_be_the_variable_gets_a_message(self):
        self.fill("x^2", "0", "1")
        self.tab.set_variable_text("e")
        self.tab.calculate()
        self.assertIn("Write one letter after d", self.errors[-1])

    def test_only_the_essential_controls_are_visible_until_requested(self):
        self.assertTrue(self.tab.options_panel.isHidden())
        self.assertTrue(self.tab.busy_panel.isHidden())
        self.tab.options_button.click()
        self.assertFalse(self.tab.options_panel.isHidden())
        self.assertEqual(self.tab.selected_method(), AUTO_METHOD)
        self.assertEqual(self.tab.method_combo.itemText(0), "Auto (exact when possible)")

    def test_enter_from_any_live_field_submits(self):
        calls = []
        with patch.object(IntegralTab, "calculate", lambda _self: calls.append(True)):
            tab = IntegralTab(panel_factory=FakeMathEditorPanel)
            self.addCleanup(tab.deleteLater)
            for field in tab.math_panel.fields.values():
                field.submitted.emit()
        self.assertEqual(len(calls), 5)

    def test_keyboard_input_goes_to_the_live_editor(self):
        self.tab.insert_at_cursor(r"\sin\left(#?\right)")
        self.tab.dispatch_editor_command("moveToPreviousChar")
        self.assertEqual(self.tab.math_panel.insertions, [r"\sin\left(#?\right)"])
        self.assertEqual(self.tab.math_panel.commands, ["moveToPreviousChar"])

    def test_auto_gives_exact_definite_result_and_plot(self):
        self.fill("x^2", "0", "1")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        record = self.records[-1]
        self.assertEqual(record["type"], "definite")
        self.assertIn("1/3", record["display"])
        self.assertEqual((record["func"], record["lower"], record["upper"]), ("x^2", "0", "1"))
        self.assertEqual(self.plots[-1][:3], ("x**2", 0.0, 1.0))
        self.assertFalse(self.tab.worker_running)
        self.assertTrue(self.tab.busy_panel.isHidden())

    def test_auto_gives_indefinite_result_without_bounds(self):
        self.fill("sin(x)")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertEqual(self.records[-1]["type"], "indefinite")
        self.assertIn("-cos(x) + C", self.records[-1]["display"])
        self.assertTrue(self.cleared)

    def test_auto_handles_infinite_bounds_including_divergence(self):
        self.fill("1/x^2", "1", "inf")
        with self.exact("compute_general_integral"):
            self.tab.calculate()
        self.assertEqual(self.records[-1]["type"], "improper")
        self.assertEqual(self.records[-1]["raw_type"], "exact")
        self.assertIn("= 1", self.records[-1]["display"])

        self.fill("1/x", "1", "inf")
        with self.exact("compute_general_integral"):
            self.tab.calculate()
        self.assertEqual(self.records[-1]["raw_type"], "divergent")
        self.assertIn("Divergent", self.records[-1]["display"])

    def test_history_records_keep_a_display_template(self):
        from qt_integral_tab import history_label

        self.fill("1/x", "1", "inf")
        with self.exact("compute_general_integral"):
            self.tab.calculate()
        record = self.records[-1]
        self.assertEqual(
            record["display"], history_label(record["display_template"], self.tab.text)
        )
        self.assertTrue(record["display"].startswith("Improper: "))

    def test_infinite_limits_still_draw_the_graph(self):
        self.fill("sin(x)/x", "-inf", "inf")
        with self.exact("compute_general_integral"):
            self.tab.calculate()
        self.assertEqual(self.records[-1]["type"], "improper")
        self.assertEqual(self.cleared, [])
        function, lower, upper, _points = self.plots[-1]
        self.assertEqual((lower, upper), (float("-inf"), float("inf")))
        self.assertIn("sin", function)
        # The animation needs a finite end, so it stays hidden.
        self.assertIsNone(self.tab.animation_total)

    def test_recognized_history_labels_the_source(self):
        from symbolic_methods import SymbolicTimeoutError

        self.fill("1/(1+x^2)", "0", "1")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()),
            patch("giac_engine.giac_integrate", return_value=None),
            patch("rule_answers.ask", return_value=None),
            patch("fricas_engine.fricas_integrate", return_value=None),
            patch("value_recognition.recognize_value", return_value="pi/4"),
        ):
            self.tab.calculate()
        self.assertIn("Recognised from", self.records[-1]["display"])
        self.assertIn("pi/4", self.records[-1]["display"])

    def test_giac_history_labels_the_source(self):
        from symbolic_methods import SymbolicTimeoutError

        self.fill("1/(1+x^2)", "0", "1")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()),
            # Auto leaves out engines that are not installed (Giac is not on Windows).
            patch("giac_engine.giac_available", return_value=True),
            patch("giac_engine.giac_integrate", return_value="pi/4"),
        ):
            self.tab.calculate()
        self.assertIn("Exact result from Giac", self.records[-1]["display"])
        self.assertIn("π/4", self.records[-1]["display"])
        self.assertEqual(self.records[-1]["exact_source"], "giac")

    def test_auto_reports_a_divergent_definite_integral(self):
        self.fill("1/x", "-1", "1")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        record = self.records[-1]
        self.assertEqual((record["type"], record["raw_type"]), ("definite", "divergent"))
        self.assertIn("Divergent", record["display"])
        self.assertNotIn("nan", record["display"])
        self.assertIsNone(record["numeric_value"])

    def test_auto_replaces_a_wrong_closed_form_with_the_checked_number(self):
        self.fill("abs(sin(x))", "0", "10")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        from giac_engine import giac_available

        if giac_available():
            # SymPy's cos(10) + 3 is rejected. Giac and the calculator's own rules both find
            # the right closed form, and either can be the first.
            self.assertIn("cos(10) + 7", self.records[-1]["display"])
            self.assertIn(self.records[-1]["exact_source"], ("giac", "rules"))
        else:
            self.assertIn("dx ≈ 6.160928474", self.records[-1]["display"])
            self.assertEqual(self.records[-1]["raw_type"], "unevaluated")

    def test_auto_simplifies_special_function_results(self):
        self.fill("sin(x^2)")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertNotIn("gamma", self.records[-1]["raw"])
        self.assertIn("fresnels", self.records[-1]["raw"])

    def test_auto_shows_a_number_when_the_exact_form_is_complicated(self):
        self.fill("sqrt(1+x^4)", "0", "1")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertIn("dx ≈ 1.089429413", self.records[-1]["display"])
        self.assertNotIn("= ≈", self.records[-1]["display"])

    def test_auto_shows_a_named_function(self):
        self.fill("sin(x)/x", "0", "pi")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertTrue(self.records[-1]["display"].endswith("= Si(π)"), self.records[-1])

    def test_auto_falls_back_to_a_number_when_exact_work_times_out(self):
        from symbolic_methods import SymbolicTimeoutError

        self.fill("exp(-x)*sin(x^2)", "0", "inf")
        with patch(
            "calculation.compute_general_integral", side_effect=SymbolicTimeoutError("slow")
        ):
            self.tab.calculate()
        record = self.records[-1]
        self.assertEqual(record["type"], "improper")
        self.assertAlmostEqual(record["numeric_value"], 0.2705135801621, places=8)
        self.assertIn("dx ≈ 0.2705135802", record["display"])

        self.fill("sin(x^2)*exp(x)", "-0.35", "2*pi")
        with patch("calculation.compute_tab1_result", side_effect=SymbolicTimeoutError("slow")):
            self.tab.calculate()
        self.assertAlmostEqual(self.records[-1]["numeric_value"], 12.8344730052, places=8)

    def test_parameters_are_resolved_before_integrating(self):
        self.fill("a*x", "0", "1", "a=2")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertEqual(self.records[-1]["params"], "a=2")
        self.assertTrue(self.records[-1]["display"].endswith("= 1"))

    def test_timeout_fallback_receives_the_cancel_event(self):
        from symbolic_methods import SymbolicTimeoutError

        for upper, symbolic in (("1", "compute_tab1_result"), ("inf", "compute_general_integral")):
            with self.subTest(upper=upper):
                self.fill("exp(-x)", "0", upper)
                with (
                    patch(f"calculation.{symbolic}", side_effect=SymbolicTimeoutError("slow")),
                    patch("calculation.numerical_fallback", return_value=(1.0, 0.0)) as fallback,
                ):
                    self.tab.calculate()
                fallback.assert_called_once()
                self.assertEqual(fallback.call_args.args, ("exp(-x)", "0", upper))
                budget = fallback.call_args.kwargs["cancel"]
                self.assertFalse(budget.is_set())
                self.tab.cancel_event.set()
                self.assertTrue(budget.is_set())

    def test_chosen_numerical_method_records_diagnostics(self):
        self.fill("sin(x)", "0", "pi")
        self.tab.set_method("Adaptive Simpson")
        self.assertFalse(self.tab.options_panel.isHidden())
        self.tab.calculate()
        record = self.records[-1]
        self.assertEqual(record["type"], "numerical")
        self.assertEqual(record["method"], "Adaptive Simpson")
        self.assertAlmostEqual(float(record["raw"]), 2.0, places=8)
        self.assertEqual(record["diagnostics"]["status"], "converged")
        self.assertEqual(self.plots[-1][0], "sin(x)")
        self.assertAlmostEqual(self.plots[-1][2], 3.141592653589793)

    def test_numerical_methods_explain_that_infinite_bounds_need_auto(self):
        self.fill("exp(-x)", "0", "inf")
        self.tab.set_method("Simpson")
        self.tab.calculate()
        self.assertEqual(self.records, [])
        self.assertIn("choose Auto for infinite limits", self.errors[-1])

    def test_comparison_records_rows_and_opens_table(self):
        rows = [{"method": "Simpson", "result": 1 / 3, "error": 0.0, "time": 0.001, "status": "ok"}]
        self.fill("x^2", "0", "1")
        with (
            patch("qt_integral_tab.compare_numerical_methods", return_value=rows),
            patch.object(IntegralTab, "_show_comparison_dialog") as dialog,
        ):
            self.tab.compare_methods()
        self.assertEqual(self.records[-1]["type"], "comparison")
        self.assertEqual(self.records[-1]["raw"], rows)
        dialog.assert_called_once_with(rows)

    def test_busy_changed_brackets_work(self):
        states = []
        self.tab.busy_changed.connect(states.append)
        self.tab._begin_work()
        self.tab._finish_work()
        self.assertEqual(states, [True, False])
        self.assertEqual(self.tab.method_text(), self.tab.method_combo.currentText())
        self.assertIsNotNone(self.tab.elapsed_seconds())

    def test_status_bar_time_matches_the_recorded_time(self):
        from qt_main_window import IntegralCalculatorWindow

        window = IntegralCalculatorWindow(panel_factory=FakeMathEditorPanel)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        records = []
        window.calculator.history_record.connect(records.append)
        window.calculator.function.set_text("x")
        window.calculator.lower.set_text("0")
        window.calculator.upper.set_text("1")
        with patch("qt_integral_tab.run_in_background", run_synchronously):
            window.calculator.calculate()
        self.assertEqual(len(records), 1)
        self.assertEqual(window.time_label.text(), f"{records[0]['elapsed']:.3f} s")

    def test_refill_restores_inputs_and_method(self):
        self.tab.refill(
            {"func": "sin(x)", "params": "", "lower": "0", "upper": "pi", "method": "Simpson"}
        )
        self.assertEqual(self.tab.get_function_text(), "sin(x)")
        self.assertEqual(self.tab.upper.get_text(), "pi")
        self.assertEqual(self.tab.selected_method(), "Simpson")
        self.tab.refill({"func": "x", "lower": "", "upper": ""})
        self.assertEqual(self.tab.selected_method(), AUTO_METHOD)

    def test_reset_button_requests_central_reset_and_reset_clears_everything(self):
        self.fill("x^2", "0", "1")
        self.tab.set_method("Simpson")
        requests = []
        self.tab.reset_requested.connect(lambda: requests.append(True))
        self.tab.reset_button.click()
        self.assertEqual(requests, [True])
        self.assertEqual(self.tab.get_function_text(), "x^2")
        self.tab.reset()
        self.assertEqual(self.tab.get_function_text(), "")
        self.assertEqual(self.tab.selected_method(), AUTO_METHOD)
        self.assertTrue(self.tab.options_panel.isHidden())

    def test_set_language_applies_the_text_to_buttons_and_field_labels(self):
        text = ui_text("English")
        self.tab.set_language(text)
        self.assertEqual(self.tab.calculate_button.text(), "Calculate")
        self.assertEqual(self.tab.method_combo.itemText(0), text["method_auto"])
        self.assertEqual(self.tab.math_panel.labels["upper"], "Upper limit:")

    def test_calculate_is_the_main_button(self):
        self.assertEqual(self.tab.calculate_button.objectName(), "primaryButton")
        self.assertNotEqual(self.tab.reset_button.objectName(), "primaryButton")

    def test_cancelling_shows_no_error(self):
        from integration_engine import CalculationCancelled

        self.fill("x^2", "0", "1")
        with patch(
            "calculation.compute_tab1_result",
            side_effect=CalculationCancelled("Calculation cancelled."),
        ):
            self.tab.calculate()
        self.assertEqual(self.errors, [])
        self.assertFalse(self.tab.worker_running)

    def test_comparison_uses_a_fresh_cancellation_event(self):
        self.fill("x", "0", "1")
        observed = []

        def compare(inputs):
            observed.append(inputs.options.cancel.is_set())
            self.tab.cancel_button.click()
            observed.append(inputs.options.cancel.is_set())
            return []

        with patch("qt_integral_tab.compare_numerical_methods", side_effect=compare):
            self.tab.compare_methods()
            self.tab.compare_methods()
        self.assertEqual(observed, [False, True, False, True])
        self.assertFalse(self.errors)

    def test_cancel_before_comparison_delivery_does_not_show_a_dialog(self):
        self.fill("x^2", "0", "1")

        def finish(_inputs):
            self.tab.cancel_button.click()
            return [{"method": "Simpson", "status": "ok", "time": 0.01}]

        with (
            patch("qt_integral_tab.compare_numerical_methods", side_effect=finish),
            patch.object(IntegralTab, "_show_comparison_dialog") as dialog,
        ):
            self.tab.compare_methods()
        dialog.assert_not_called()
        self.assertFalse(self.records)
        self.assertFalse(self.errors)
        self.assertFalse(self.tab.worker_running)

    def test_errors_come_with_hints(self):
        self.fill("sinx", "0", "1")
        self.tab.calculate()
        message = self.errors[-1]
        self.assertIn("Suggestions", message)
        self.assertIn("Missing parameter values for: i, n, s", message)
        self.assertIn("Did you mean sin(x)?", message)

    def test_unknown_messages_are_kept(self):
        table = ui_text("English")["message_text"]
        self.assertEqual(
            translate_message("Something new happened.", table), "Something new happened."
        )
        self.assertEqual(
            translate_message("Only variable x is allowed.", None), "Only variable x is allowed."
        )

    def test_friendly_error_suggests_function_parentheses(self):
        message = friendly_error_message("Only variable x is allowed.", "sinx", "0", "1")
        self.assertIn("sin(x)", message)

    def test_history_mentions_principal_value(self):
        self.fill("1/x", "-1", "1")
        pv = {"raw": "0", "value": 0.0, "source": "exact"}
        with patch("principal_value.principal_value", return_value=pv):
            self.tab.calculate()
        record = self.records[-1]
        self.assertIn("Divergent", record["display"])
        self.assertIn("(principal value 0)", record["display"])
        self.assertEqual(record["principal_value"], pv)

    def test_limit_parameters_use_the_same_defaults_as_the_function(self):
        self.fill("a*x", "-b", "a+b")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=1, b=1")
        self.fill("x", "-inf", "pi/2")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "")

    def test_parameter_only_in_limit_survives_calculation_and_history(self):
        self.fill("x", "0", "a", "a=5")
        with self.exact("compute_tab1_result"):
            self.tab.calculate()
        self.assertEqual(self.errors, [])
        record = self.records[-1]
        self.assertEqual((record["raw"], record["upper"]), ("25/2", "5"))
        self.tab.reset()
        self.tab.refill(record)
        self.assertEqual(self.tab.upper.get_text(), "a")
        self.assertEqual(self.tab.parameters.get_text(), "a=5")
        self.assertEqual(self.tab.preview_request("a=3")[1:], (0.0, 3.0))

    def test_limit_letters_follow_variable_and_keep_exact_values(self):
        self.fill("t", "-x", "x/2", "x=pi")
        self.tab.set_variable_text("t")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "x=pi")
        context = self.tab._read_inputs()
        self.assertEqual((context["lower"], context["upper"]), ("-pi", "pi/2"))
        self.tab.upper.set_text("t")
        with self.assertRaises(ValueError):
            self.tab._read_inputs()

    def test_dragging_one_end_keeps_the_other_linked_to_its_parameter(self):
        self.fill("a*x", "0", "a+1", "a=2")
        with patch.object(self.tab, "recalculate"):
            self.tab.apply_dragged_limits(1.0, 3.0, span=4.0)
        self.assertEqual(self.tab.upper.get_text(), "a+1")
        self.assertEqual(self.tab.preview_request("a=4")[1:], (1.0, 5.0))

    def test_method_comparison_keeps_typed_limits_and_differential(self):
        self.fill("x*t", "x", "0", "x=2")
        self.tab.set_variable_text("t")
        rows = [{"method": "Simpson", "result": -4.0, "time": 0.001, "status": "ok"}]
        with (
            patch("qt_integral_tab.compare_numerical_methods", return_value=rows),
            patch.object(IntegralTab, "_show_comparison_dialog"),
        ):
            self.tab.compare_methods()
        self.assertEqual(self.errors, [])
        record = self.records[-1]
        self.assertIn(" dt", record["display"])
        self.tab.reset()
        self.tab.refill(record)
        self.assertEqual(self.tab.variable.get_text(), "t")
        self.assertEqual(self.tab.function.get_text(), "x*t")
        self.assertEqual(self.tab.lower.get_text(), "x")
        self.assertEqual(self.tab.parameters.get_text(), "x=2")

    def test_dragged_limits_fill_fields_and_calculate(self):
        self.fill("cos(x)", "0", "1")
        with self.exact("compute_tab1_result"):
            self.tab.apply_dragged_limits(0.0, 1.5702, span=2.0)
        self.assertEqual((self.tab.lower.get_text(), self.tab.upper.get_text()), ("0", "pi/2"))
        self.assertEqual(len(self.records), 1)
        self.assertEqual((self.records[0]["lower"], self.records[0]["upper"]), ("0", "pi/2"))

    def test_dragged_limit_keeps_the_other_text(self):
        self.fill("x", "pi/4", "1")
        with patch.object(self.tab, "recalculate"):
            self.tab.apply_dragged_limits(0.7853981633974483, 2.6, span=3.0)
        self.assertEqual((self.tab.lower.get_text(), self.tab.upper.get_text()), ("pi/4", "2.6"))

    def test_dragged_limit_snaps_to_the_mirror(self):
        self.fill("x", "-1", "0.37")
        with patch.object(self.tab, "recalculate"):
            self.tab.apply_dragged_limits(-0.371, 0.37, span=60.0)
        self.assertEqual(self.tab.lower.get_text(), "-0.37")

    def test_release_during_calculation_restarts(self):
        shown = []
        self.fill("x", "0", "1")
        with (
            patch("qt_integral_tab.show_information_dialog", lambda *args: shown.append(args)),
            patch.object(self.tab, "calculate") as calculate,
        ):
            self.tab.worker_running = True
            self.tab.recalculate()
            self.assertEqual(shown, [])
            self.assertTrue(self.tab.cancel_event.is_set())
            calculate.assert_not_called()
            self.tab._finish_work()
            for _ in range(3):
                self.app.processEvents()
            calculate.assert_called_once()

    def test_stop_cancels_a_pending_restart(self):
        self.fill("x", "0", "1")
        with patch.object(self.tab, "calculate") as calculate:
            self.tab.worker_running = True
            self.tab.recalculate()
            self.tab.cancel_button.click()
            self.tab._finish_work()
            for _ in range(3):
                self.app.processEvents()
            calculate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
