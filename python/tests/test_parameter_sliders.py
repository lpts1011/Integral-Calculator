"""Sliders for numeric parameters: a live preview while dragging, a calculation on release."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from interactive_values import numeric_parameters, replace_parameter
from PySide6.QtWidgets import QApplication
from qt_parameter_sliders import ParameterSliders


class ParameterTextTests(unittest.TestCase):
    def test_only_numeric_parameters_get_sliders(self):
        self.assertEqual(numeric_parameters("a=2, b=pi, c=a+1"), {"a": 2.0, "b": 3.141592653589793})

    def test_invalid_text_gives_none(self):
        self.assertEqual(numeric_parameters("a=, b"), {})
        self.assertEqual(numeric_parameters(""), {})

    def test_replace_parameter_keeps_order(self):
        self.assertEqual(replace_parameter("a=2, b=pi; c=3", "b", "1.5"), "a=2, b=1.5; c=3")
        self.assertEqual(replace_parameter("a = 2", "a", "pi/2"), "a = pi/2")

    def test_replace_parameter_of_unknown_name_leaves_text(self):
        self.assertEqual(replace_parameter("a=2", "b", "1"), "a=2")


class FunctionLetterTests(unittest.TestCase):
    def test_letters_besides_x_are_parameters(self):
        from parameter_utils import parameter_names

        for function, expected in (
            ("a*sin(x^2)*e^x", ["a"]),
            ("b*x+a", ["b", "a"]),
            ("k*exp(-k*x)+pi", ["k"]),
            ("abx", ["a", "b"]),
            ("alpha*x", ["alpha"]),
            ("x^2", []),
            ("", []),
        ):
            with self.subTest(function=function):
                self.assertEqual(parameter_names(function), expected)

    def test_a_function_without_brackets_is_no_product_of_letters(self):
        from parameter_utils import parameter_names

        for function in ("sinx", "s i n x", "2cosx+1", "logx", "sin(", "foo(x)", "sqrtx"):
            with self.subTest(function=function):
                self.assertIsNone(parameter_names(function))

    def test_values_keep_their_text(self):
        from parameter_utils import assignment_texts

        self.assertEqual(assignment_texts("a=2, b = pi/2; c="), {"a": "2", "b": "pi/2"})


class ParameterSliderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.sliders = ParameterSliders()
        self.addCleanup(self.sliders.deleteLater)
        self.changing = []
        self.committed = []
        self.sliders.value_changing.connect(lambda n, v: self.changing.append((n, v)))
        self.sliders.value_committed.connect(lambda n, v: self.committed.append((n, v)))

    def test_hidden_without_parameters(self):
        self.sliders.set_parameters({})
        self.assertTrue(self.sliders.isHidden())
        self.sliders.set_parameters({"a": 2.0})
        self.assertFalse(self.sliders.isHidden())

    def test_default_range_is_value_plus_minus_5(self):
        self.sliders.set_parameters({"a": 2.0})
        self.assertEqual(self.sliders.range_of("a"), (-3.0, 7.0))
        self.assertAlmostEqual(self.sliders.value_of("a"), 2.0)

    def test_range_survives_edit(self):
        self.sliders.set_parameters({"a": 2.0})
        self.sliders.set_range("a", 0.0, 1.0)
        self.sliders.set_parameters({"a": 0.5, "b": 1.0})
        self.assertEqual(self.sliders.range_of("a"), (0.0, 1.0))
        self.assertEqual(self.sliders.names(), ["a", "b"])
        self.sliders.set_parameters({"b": 1.0})
        self.assertEqual(self.sliders.names(), ["b"])

    def test_value_outside_the_range_widens_it(self):
        self.sliders.set_parameters({"a": 2.0})
        self.sliders.set_range("a", 0.0, 1.0)
        self.sliders.set_parameters({"a": 3.0})
        self.assertEqual(self.sliders.range_of("a"), (0.0, 3.0))

    def test_setting_parameters_emits_nothing(self):
        self.sliders.set_parameters({"a": 2.0})
        self.sliders.set_parameters({"a": 4.0})
        self.assertEqual((self.changing, self.committed), ([], []))

    def test_drag_changes_then_commits_once(self):
        self.sliders.set_parameters({"a": 1.0})
        slider = self.sliders.slider("a")
        slider.setSliderDown(True)
        slider.setValue(600)  # -4 + 0.6 * 10 = 2
        self.sliders.flush()
        self.assertEqual(len(self.changing), 1)
        self.assertAlmostEqual(self.changing[0][1], 2.0)
        self.assertEqual(self.committed, [])
        slider.setSliderDown(False)
        self.assertEqual(len(self.committed), 1)
        self.assertAlmostEqual(self.committed[0][1], 2.0)

    def test_the_box_and_the_slider_show_one_value(self):
        self.sliders.set_parameters({"a": 1.0})
        edit = self.sliders.value_edit("a")
        self.assertEqual(edit.text(), "1")
        self.sliders.slider("a").setValue(600)
        self.assertEqual(edit.text(), "2")
        self.sliders.set_parameters({"a": 3.14159}, {"a": "pi"})
        self.assertEqual(edit.text(), "pi")
        self.assertAlmostEqual(self.sliders.value_of("a"), 3.14, places=2)

    def test_a_typed_value_is_announced_as_written(self):
        typed = []
        self.sliders.value_typed.connect(lambda n, t: typed.append((n, t)))
        self.sliders.set_parameters({"a": 1.0})
        edit = self.sliders.value_edit("a")
        edit.editingFinished.emit()  # Nothing was changed.
        edit.setText("sqrt(2)")
        edit.editingFinished.emit()
        edit.setText("")
        edit.editingFinished.emit()
        self.assertEqual(typed, [("a", "sqrt(2)")])
        self.assertEqual(edit.text(), "sqrt(2)")

    def test_keyboard_step_commits(self):
        self.sliders.set_parameters({"a": 1.0})
        self.sliders.slider("a").setValue(510)
        self.assertEqual(len(self.committed), 1)
        self.assertAlmostEqual(self.committed[0][1], 1.1)

    def test_range_boxes_set_the_range(self):
        self.sliders.set_parameters({"a": 1.0})
        low, high = self.sliders.range_edits("a")
        low.setText("0")
        low.editingFinished.emit()
        high.setText("2")
        high.editingFinished.emit()
        self.assertEqual(self.sliders.range_of("a"), (0.0, 2.0))
        high.setText("-1")  # below the minimum: refused
        high.editingFinished.emit()
        self.assertEqual(self.sliders.range_of("a"), (0.0, 2.0))
        self.assertEqual(high.text(), "2")


class TabPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from qt_integral_tab import IntegralTab
        from test_qt_integral_tab import FakeMathEditorPanel

        self.tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(self.tab.deleteLater)

    def fill(self, function, lower, upper, parameters):
        self.tab.set_function_text(function)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)
        self.tab.set_parameter_text(parameters)

    def test_preview_request_resolves_the_parameters(self):
        self.fill("sin(a*x)", "0", "pi", "a=1")
        function, lower, upper = self.tab.preview_request("a=2")
        self.assertEqual(function.replace(" ", ""), "sin(2*x)")
        self.assertEqual(lower, 0.0)
        self.assertAlmostEqual(upper, 3.141592653589793)

    def test_no_preview_for_indefinite_or_invalid(self):
        self.fill("sin(a*x)", "", "", "a=1")
        self.assertIsNone(self.tab.preview_request("a=2"))
        self.fill("sin(a*x)", "0", "oo", "a=1")
        self.assertIsNone(self.tab.preview_request("a=2"))
        self.fill("sin(a*x)", "0", "1", "a=1")
        self.assertIsNone(self.tab.preview_request("a="))

    def test_letters_get_a_value_and_keep_it(self):
        self.fill("a*x+b", "0", "1", "a=3")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=3, b=1")
        self.tab.set_function_text("x")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "")
        self.tab.set_function_text("a*x")
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=3")
        self.tab.set_function_text("a*sin(")  # Half-typed.
        self.tab.follow_letters()
        self.assertEqual(self.tab.parameters.get_text(), "a=3")

    def test_a_result_is_stale_once_an_input_changes(self):
        seen = []
        self.tab.stale_changed.connect(seen.append)
        self.fill("a*x", "0", "1", "a=1")
        self.tab._mark_calculated()
        self.assertEqual(seen, [])
        self.tab.set_parameter_text("a=2")
        self.tab.set_parameter_text("a = 1")
        self.assertEqual(seen, [True, False])
        self.tab.lower.set_text("1/2")
        self.tab.lower.changed.emit("1/2")
        self.tab.reset()
        self.assertEqual(seen, [True, False, True, False])

    def test_parameter_text_changes_are_announced(self):
        seen = []
        self.tab.parameters_text_changed.connect(seen.append)
        self.tab.set_parameter_text("a=3")
        self.tab.parameters.changed.emit("a=4")
        self.assertEqual(seen, ["a=3", "a=4"])


class WindowSliderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_drag_previews_then_commits(self):
        from qt_main_window import IntegralCalculatorWindow
        from test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(window.deleteLater)
        calculator, plot = window.calculator, window.plot_widget
        calculator.parameter_text = "a=1"
        calculator.parameters_text_changed.emit("a=1")
        sliders = window.parameter_sliders
        self.assertEqual(sliders.names(), ["a"])
        slider = sliders.slider("a")
        with patch.object(plot, "has_plot", return_value=True, create=True):
            slider.setSliderDown(True)
            slider.setValue(600)
            sliders.flush()
        self.assertEqual(calculator.preview_requests, ["a=2"])
        self.assertEqual(plot.previews, [("sin(2*x)", 0.0, 3.14)])
        slider.setSliderDown(False)
        self.assertEqual(calculator.parameter_text, "a=2")
        self.assertEqual(calculator.recalculate_calls, 1)

    def test_a_typed_value_stays_exact_and_a_bad_one_is_refused(self):
        from qt_main_window import IntegralCalculatorWindow
        from test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(window.deleteLater)
        window.calculator.parameters_text_changed.emit("a=1, b=2")
        window.parameter_sliders.value_typed.emit("a", "pi/2")
        self.assertEqual(window.calculator.parameter_text, "a=pi/2, b=2")
        self.assertEqual(window.parameter_sliders.value_edit("a").text(), "pi/2")
        window.parameter_sliders.value_typed.emit("b", "two")
        self.assertEqual(window.calculator.parameter_text, "a=pi/2, b=2")
        self.assertEqual(window.parameter_sliders.value_edit("b").text(), "2")

    def test_keyboard_step_is_written_without_snapping(self):
        from qt_main_window import IntegralCalculatorWindow
        from test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(window.deleteLater)
        window.calculator.parameters_text_changed.emit("a=1")
        window.parameter_sliders.slider("a").setValue(503)  # 1.03, a key step
        self.assertEqual(window.calculator.parameter_text, "a=1.03")

    def test_a_key_step_on_a_large_value_moves(self):
        from qt_main_window import IntegralCalculatorWindow
        from test_qt_main_window import _FakeCalculator, _FakePlot, _FakeResultWorkspace

        window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.addCleanup(window.deleteLater)
        window.calculator.parameters_text_changed.emit("a=1234")
        sliders = window.parameter_sliders
        self.assertEqual([edit.text() for edit in sliders.range_edits("a")], ["1229", "1239"])
        sliders.slider("a").setValue(510)
        self.assertEqual(window.calculator.parameter_text, "a=1234.1")


if __name__ == "__main__":
    unittest.main()
