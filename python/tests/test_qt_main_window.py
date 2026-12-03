import os
import types
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from PySide6.QtCore import QEventLoop, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

import qt_dialogs
from qt_async import run_in_background
from qt_dialogs import (
    build_text_dialog,
    show_error_dialog,
    show_information_dialog,
    show_steps_dialog,
    show_usage_dialog,
)
from qt_plot import QtPlotWidget


def _wait_for_workers():
    """Let background work finish and deliver its signals to this thread."""
    QThreadPool.globalInstance().waitForDone(10000)
    for _ in range(5):
        QApplication.processEvents()


class _FakeMathPanel:
    def __init__(self):
        self.theme_name = "Light"

    def set_theme(self, name):
        self.theme_name = name


class _FakeField:
    def __init__(self):
        self.value = ""

    def set_text(self, value):
        self.value = str(value)


class _FakeCalculator(QWidget):
    history_record = Signal(object)
    plot_requested = Signal(str, float, float, object)
    plot_clear_requested = Signal()
    reset_requested = Signal()
    animation_requested = Signal()
    animation_stop_requested = Signal()
    animation_speed_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.math_panel = _FakeMathPanel()
        self.animation_total = None
        self.animation_speed = 1.0
        self.animation_available = None
        self.animation_states = []
        self.lower = _FakeField()
        self.upper = _FakeField()
        self.function_text = ""
        self.parameter_text = ""
        self.method = "Auto"
        self.language_text = {}
        self.refilled = None
        self.calculate_calls = 0
        self.reset_calls = 0
        self.keyboard_insertions = []
        self.keyboard_commands = []

    def get_function_text(self):
        return self.function_text

    def set_function_text(self, value):
        self.function_text = str(value)

    def set_parameter_text(self, value):
        self.parameter_text = str(value)
        return True

    def set_method(self, method):
        self.method = method

    def insert_at_cursor(self, latex):
        self.keyboard_insertions.append(latex)

    def dispatch_editor_command(self, command):
        self.keyboard_commands.append(command)

    def set_language(self, text):
        self.language_text = dict(text)

    def refill(self, record):
        self.refilled = record
        self.function_text = str(record.get("func", ""))

    def calculate(self):
        self.calculate_calls += 1

    def reset(self):
        self.reset_calls += 1
        self.function_text = ""

    def set_animation_available(self, available):
        self.animation_available = bool(available)

    def set_animation_state(self, state):
        self.animation_states.append(state)


class _FakePlot(QWidget):
    animation_state_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = None
        self.plot_calls = []
        self.clear_calls = 0
        self.animation_state = "idle"
        self.animation_calls = []
        self.animation_speeds = []

    def has_plot(self):
        return bool(self.plot_calls)

    def play_area_animation(self, total):
        self.animation_calls.append(("play", total))
        self.animation_state = "playing"

    def stop_area_animation(self):
        self.animation_calls.append(("stop",))
        self.animation_state = "idle"

    def set_animation_speed(self, speed):
        self.animation_speeds.append(speed)

    def set_theme(self, theme):
        self.theme = theme

    def set_labels(self, text):
        self.labels = dict(text)

    def plot_function(self, *args):
        self.plot_calls.append(args)

    def clear(self):
        self.clear_calls += 1


class _FakeResultWorkspace(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.records = []
        self.text = {}
        self.theme_name = "Light"
        self.clear_calls = 0
        self.scroll_calls = 0

    def set_record(self, record):
        self.records.append(record)

    def set_text(self, text):
        self.text = dict(text)

    def set_theme(self, theme_name):
        self.theme_name = theme_name

    def clear(self):
        self.clear_calls += 1

    def scroll_to_steps(self):
        self.scroll_calls += 1


class QtPrimitiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _wait_for_finished(self, start):
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(3000)
        worker = start(loop.quit)
        loop.exec()
        timeout.stop()
        return worker

    def test_background_worker_emits_result_then_finished(self):
        events = []
        pool = QThreadPool()

        def start(finished):
            return run_in_background(
                pool,
                lambda: "result",
                lambda value: events.append(("result", value)),
                lambda error: events.append(("error", error)),
                lambda: (events.append(("finished", None)), finished()),
            )

        self._wait_for_finished(start)
        self.assertEqual([("result", "result"), ("finished", None)], events)

    def test_background_worker_emits_error_then_finished(self):
        events = []
        pool = QThreadPool()

        def fail():
            raise ValueError("calculation failed")

        def start(finished):
            return run_in_background(
                pool,
                fail,
                lambda value: events.append(("result", value)),
                lambda error: events.append(("error", str(error))),
                lambda: (events.append(("finished", None)), finished()),
            )

        self._wait_for_finished(start)
        self.assertEqual(
            [("error", "calculation failed"), ("finished", None)],
            events,
        )

    def test_plot_widget_can_clear_and_plot(self):
        widget = QtPlotWidget()
        widget.plot_function("x^2", -1, 1)
        self.assertGreater(len(widget.axes.lines), 0)
        widget.clear()
        self.assertEqual(len(widget.axes.lines), 0)

    def test_plot_uses_human_readable_exponential_and_power_notation(self):
        widget = QtPlotWidget()
        widget.plot_function("exp(x)*sin(x**2)", 1, 2)
        expected = "e^x · sin(x^2)"
        self.assertEqual(widget.axes.get_title(), f"Function Graph: {expected}")
        _handles, labels = widget.axes.get_legend_handles_labels()
        self.assertIn(f"f(x) = {expected}", labels)
        self.assertNotIn("exp(", widget.axes.get_title())
        self.assertNotIn("**", widget.axes.get_title())

    def test_plot_widget_starts_with_shared_clear_state(self):
        widget = QtPlotWidget()
        self.assertEqual(widget.axes.get_title(), "Function Graph")
        self.assertTrue(any(line.get_visible() for line in widget.axes.get_xgridlines()))
        self.assertTrue(any(line.get_visible() for line in widget.axes.get_ygridlines()))

    def test_plot_widget_exposes_navigation_toolbar(self):
        widget = QtPlotWidget()
        self.assertIsInstance(widget.toolbar, NavigationToolbar2QT)
        self.assertGreater(len(widget.toolbar.actions()), 0)
        self.assertIsNotNone(widget.toolbar.home)
        self.assertIsNotNone(widget.toolbar.pan)
        self.assertIsNotNone(widget.toolbar.zoom)
        self.assertIsNotNone(widget.toolbar.save_figure)

    def test_plot_never_uses_cursors_that_crash_qt_on_macos(self):
        from matplotlib.backend_tools import Cursors

        widget = QtPlotWidget()
        expected = {
            Cursors.WAIT: Qt.CursorShape.BusyCursor,
            Cursors.MOVE: Qt.CursorShape.OpenHandCursor,
            Cursors.HAND: Qt.CursorShape.PointingHandCursor,
            Cursors.SELECT_REGION: Qt.CursorShape.CrossCursor,
        }
        for cursor, shape in expected.items():
            with self.subTest(cursor=cursor):
                widget.canvas.set_cursor(cursor)
                self.assertEqual(widget.canvas.cursor().shape(), shape)

    def test_plot_widget_applies_theme_without_reimplementing_sampling(self):
        widget = QtPlotWidget()
        widget.set_theme(
            {
                "plot_bg": "#102030",
                "fg": "#f0f0f0",
                "muted": "#a0a0a0",
                "grid": "#303030",
                "accent": "#00aaee",
                "success": "#00cc66",
                "danger": "#ee3355",
            }
        )
        widget.plot_function("x", 0, 1)
        self.assertEqual(widget.figure.get_facecolor()[:3], (16 / 255, 32 / 255, 48 / 255))
        self.assertGreater(len(widget.axes.lines), 0)

    def test_text_dialog_contains_read_only_content_and_copy_button(self):
        dialog = build_text_dialog(None, "Steps", "content", copy_button=True)
        self.assertEqual(dialog.editor.toPlainText(), "content")
        self.assertTrue(dialog.editor.isReadOnly())
        self.assertTrue(dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose))
        dialog.copy_button.click()
        self.assertEqual(QGuiApplication.clipboard().text(), "content")
        dialog.close()

    def test_copy_label_is_optional_and_propagates_through_all_helpers(self):
        default_dialog = build_text_dialog(
            None,
            "Default",
            "content",
            copy_button=True,
        )
        self.assertEqual(default_dialog.copy_button.text(), "Copy")
        default_dialog.close()

        direct_dialog = qt_dialogs.show_text_dialog(
            None,
            "Direct",
            "content",
            copy_button=True,
            copy_label="复制",
        )
        self.assertEqual(direct_dialog.copy_button.text(), "复制")
        direct_dialog.close()

        for helper in (show_steps_dialog, show_usage_dialog):
            with self.subTest(helper=helper.__name__):
                dialog = helper(None, "Title", "content", copy_label="复制")
                self.assertEqual(dialog.copy_button.text(), "复制")
                dialog.close()

    def test_shown_dialog_deletes_on_close_and_leaves_open_registry(self):
        dialog = qt_dialogs.show_text_dialog(None, "Details", "content")
        self.assertTrue(dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose))
        self.assertIn(dialog, qt_dialogs._OPEN_DIALOGS)
        dialog.close()
        QApplication.processEvents()
        self.assertNotIn(dialog, qt_dialogs._OPEN_DIALOGS)

    def test_information_and_error_helpers_return_valid_modal_results(self):
        for helper in (show_information_dialog, show_error_dialog):
            with self.subTest(helper=helper.__name__):
                modal_state = []

                def accept_modal():
                    dialog = QApplication.activeModalWidget()
                    if dialog is not None:
                        modal_state.append(dialog.windowModality())
                        dialog.accept()

                QTimer.singleShot(0, accept_modal)
                result = helper(None, "Title", "content")
                QApplication.processEvents()

                self.assertEqual(result, QDialog.DialogCode.Accepted)
                self.assertNotIsInstance(result, qt_dialogs.TextDialog)
                self.assertEqual(modal_state, [Qt.WindowModality.ApplicationModal])
                self.assertNotIn(result, qt_dialogs._OPEN_DIALOGS)
                self.assertEqual(qt_dialogs._OPEN_DIALOGS, set())

    def test_text_dialog_helpers_create_read_only_surfaces(self):
        helpers = (show_steps_dialog, show_usage_dialog)
        for helper in helpers:
            with self.subTest(helper=helper.__name__):
                dialog = helper(None, "Title", "content")
                self.assertEqual(dialog.editor.toPlainText(), "content")
                self.assertTrue(dialog.editor.isReadOnly())
                dialog.close()


class QtMainWindowWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from qt_main_window import IntegralCalculatorWindow

        self.window = IntegralCalculatorWindow(
            tab_factory=_FakeCalculator,
            plot_factory=_FakePlot,
            result_workspace_factory=_FakeResultWorkspace,
        )
        self.calculator = self.window.calculator

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        QApplication.processEvents()

    def test_workspace_has_one_toolbar_one_calculator_and_history(self):
        self.assertEqual(len(self.window.findChildren(type(self.window.toolbar))), 1)
        self.assertFalse(hasattr(self.window, "tabs"))
        self.assertIsInstance(self.calculator, _FakeCalculator)
        self.assertEqual(self.window.workspace.count(), 2)
        self.assertEqual(self.window.left_workspace.count(), 2)
        self.assertIsNotNone(self.window.history_list)

    def test_keyboard_and_history_refill_target_the_calculator(self):
        self.window.insert_math_at_cursor(r"\sin\left(#?\right)")
        self.window.dispatch_math_command("moveToPreviousChar")
        self.assertEqual(self.calculator.keyboard_insertions, [r"\sin\left(#?\right)"])
        self.assertEqual(self.calculator.keyboard_commands, ["moveToPreviousChar"])

        self.window.add_history({"type": "definite", "display": "record", "func": "sin(x)"})
        self.window.refill_history_row(0)
        self.assertEqual(self.calculator.get_function_text(), "sin(x)")
        self.assertIs(self.window.result_workspace.records[-1], self.window.history[0])

    def test_math_keyboard_is_a_toggleable_always_on_top_tool_window(self):
        self.assertFalse(hasattr(self.window, "template_combo"))
        self.assertFalse(hasattr(self.window, "insert_template_button"))
        self.assertFalse(hasattr(self.window, "favorite_combo"))
        self.assertFalse(hasattr(self.window, "export_button"))
        self.assertIsNone(self.window.math_keyboard)
        self.assertEqual(
            self.window.math_keyboard_button.focusPolicy(), Qt.FocusPolicy.NoFocus
        )

        self.window.math_keyboard_button.click()
        keyboard = self.window.math_keyboard
        self.assertIsNotNone(keyboard)
        self.assertTrue(self.window.math_keyboard_button.isChecked())
        self.assertFalse(keyboard.isHidden())
        self.assertTrue(keyboard.isWindow())
        self.assertIs(keyboard.parent(), self.window)
        flags = keyboard.windowFlags()
        self.assertTrue(flags & Qt.WindowType.Tool)
        self.assertTrue(flags & Qt.WindowType.WindowStaysOnTopHint)

        self.window.math_keyboard_button.click()
        self.assertFalse(self.window.math_keyboard_button.isChecked())
        self.assertTrue(keyboard.isHidden())

        self.window.math_keyboard_button.click()
        keyboard.close()
        QApplication.processEvents()
        self.assertFalse(self.window.math_keyboard_button.isChecked())
        self.assertTrue(keyboard.isHidden())

    def test_double_click_refills_and_recalculates_any_record(self):
        for record in (
            {"type": "numerical", "display": "numerical", "func": "x", "method": "Simpson"},
            {"type": "improper", "display": "improper", "func": "1/x"},
        ):
            self.window.add_history(record)
        self.window.refill_and_compute_history_row(0)
        self.window.refill_and_compute_history_row(1)
        self.assertEqual(self.calculator.calculate_calls, 2)
        self.assertEqual(self.calculator.refilled["type"], "improper")

    def test_language_updates_window_controls_and_calculator(self):
        self.window.change_language("中文（简体）")
        self.assertEqual(self.window.windowTitle(), self.window.text["title"])
        self.assertEqual(self.window.usage_button.text(), self.window.text["usage"])
        self.assertEqual(self.window.language_label.text(), "语言：")
        self.assertEqual(self.window.math_keyboard_button.text(), self.window.text["math_keyboard"])
        self.assertEqual(self.calculator.language_text["title"], self.window.text["title"])
        self.assertEqual(self.window.result_workspace.text["exact_result"], "精确结果")
        self.assertEqual(self.window.language_combo.count(), 2)

    def test_theme_reaches_plot_and_every_math_panel(self):
        self.window.apply_theme("Dark")
        self.assertEqual(self.window.theme_name, "Dark")
        self.assertIs(self.window.plot_widget.theme, self.window.theme)
        self.assertEqual(self.calculator.math_panel.theme_name, "Dark")
        self.assertEqual(self.window.result_workspace.theme_name, "Dark")

    def test_calculator_signals_feed_central_history_plot_and_reset(self):
        self.calculator.history_record.emit({"type": "definite", "display": "row"})
        self.assertEqual(self.window.history_list.count(), 1)
        self.calculator.plot_requested.emit("x", 0.0, 1.0, None)
        self.assertEqual(self.window.plot_widget.plot_calls[-1], ("x", 0.0, 1.0, None))

        self.calculator.reset_requested.emit()
        self.assertEqual(self.window.history, [])
        self.assertGreaterEqual(self.window.plot_widget.clear_calls, 1)

    def test_show_animation_and_its_speed_reach_the_graph(self):
        plot = self.window.plot_widget
        self.assertEqual(plot.animation_speeds, [1.0])
        self.calculator.animation_speed_changed.emit(2.5)
        self.assertEqual(plot.animation_speeds[-1], 2.5)
        self.calculator.animation_total = 0.5
        self.calculator.plot_requested.emit("x", 0.0, 1.0, None)
        self.assertTrue(self.calculator.animation_available)
        self.calculator.animation_requested.emit()
        self.assertEqual(plot.animation_calls[-1], ("play", 0.5))
        self.calculator.animation_requested.emit()
        self.assertEqual(plot.animation_calls[-1], ("stop",))

    def test_history_keeps_the_latest_records(self):
        with patch("qt_main_window.HISTORY_LIMIT", 3):
            for index in range(5):
                self.window.add_history({"type": "definite", "display": f"row {index}", "raw": "1"})
        self.assertEqual([record["display"] for record in self.window.history], ["row 2", "row 3", "row 4"])
        self.assertEqual(self.window.history_list.count(), 3)
        self.assertEqual(self.window.history_list.item(0).text(), "row 2")

    def test_central_reset_clears_history_results_and_inputs(self):
        self.window.add_history({"type": "definite", "display": "row", "raw": "1"})
        self.window.reset_inputs()
        self.assertEqual(self.window.history, [])
        self.assertEqual(self.window.history_list.count(), 0)
        self.assertIsNone(self.window.last_record)
        self.assertGreaterEqual(self.window.result_workspace.clear_calls, 1)
        self.assertEqual(self.calculator.reset_calls, 1)

    def test_usage_reuses_its_content_generator(self):
        with patch("qt_main_window.show_usage_dialog") as usage_dialog:
            usage = self.window.show_usage_instructions()
        self.assertIn("sin(x)", usage)
        usage_dialog.assert_called_once()

    def test_steps_panel_under_the_graph_follows_the_latest_result(self):
        panel = self.window.steps_panel
        self.assertIs(panel.parent(), self.window.right_panel)
        self.assertFalse(hasattr(self.window, "steps_button"))
        self.assertEqual(panel.content(), self.window.text["steps_empty"])

        record = {"type": "definite", "display": "row"}
        with patch(
            "qt_main_window.build_steps_for_record", return_value="the steps"
        ) as builder:
            self.window.add_history(record)
            self.assertEqual(panel.content(), self.window.text["steps_building"])
            _wait_for_workers()
        builder.assert_called_once_with(record, self.window.text["message_text"])
        self.assertEqual(panel.content(), "the steps")

        with patch("qt_main_window.build_steps_for_record", return_value="中文步骤"):
            self.window.change_language("中文（简体）")
            _wait_for_workers()
        self.assertEqual(panel.title_label.text(), "解题步骤")
        self.assertEqual(panel.content(), "中文步骤")

        self.window.reset_inputs()
        self.assertEqual(panel.content(), self.window.text["steps_empty"])

    def test_steps_panel_drops_an_older_result_and_shows_errors(self):
        panel = self.window.steps_panel
        with patch(
            "qt_main_window.build_steps_for_record",
            side_effect=lambda record, _table: record["display"],
        ):
            self.window.add_history({"type": "definite", "display": "first"})
            stale = panel._generation
            self.window.add_history({"type": "definite", "display": "second"})
            _wait_for_workers()
        self.assertEqual(panel.content(), "second")
        panel._finish((stale, "first"))
        self.assertEqual(panel.content(), "second")

        with patch(
            "qt_main_window.build_steps_for_record",
            side_effect=ValueError("No calculation result is available. Run a calculation first."),
        ):
            self.window.change_language("中文（简体）")
            _wait_for_workers()
        self.assertEqual(panel.content(), "还没有计算结果。请先进行一次计算。")

    def test_history_button_opens_the_history_window(self):
        self.assertIsNone(self.window.findChild(QLabel, "historyLabel"))
        self.assertTrue(self.window.history_dialog.isHidden())
        self.assertIs(self.window.history_list.window(), self.window.history_dialog)
        self.window.add_history({"type": "definite", "display": "row", "func": "x^3"})

        self.window.history_button.click()
        dialog = self.window.history_dialog
        self.assertFalse(dialog.isHidden())
        self.assertEqual(dialog.windowTitle(), "History")
        self.assertEqual(self.window.history_button.text(), "History")
        self.assertEqual(self.window.history_list.item(0).text(), "row")

        self.window.history_list.itemClicked.emit(self.window.history_list.item(0))
        self.assertEqual(self.calculator.get_function_text(), "x^3")

        self.window.change_language("中文（简体）")
        self.assertEqual(dialog.windowTitle(), "历史记录")
        self.assertEqual(self.window.history_button.text(), "历史记录")
        self.assertEqual(dialog.tip_label.text(), self.window.text["history_tip"])
        dialog.close()

    def test_copy_enabled_dialogs_receive_localized_copy_label(self):
        self.window.change_language("中文（简体）")
        copy_label = self.window.text["copy"]
        panel = self.window.steps_panel
        self.assertEqual(panel.copy_button.text(), copy_label)
        with patch("qt_main_window.build_steps_for_record", return_value="steps"):
            self.window.add_history({"type": "definite", "display": "row"})
            _wait_for_workers()
        panel.copy_button.click()
        self.assertEqual(QApplication.clipboard().text(), "steps")

        with patch("qt_main_window.show_usage_dialog") as usage_dialog:
            usage = self.window.show_usage_instructions()
        usage_dialog.assert_called_once_with(
            self.window,
            self.window.text["usage"],
            usage,
            copy_label,
        )

    def test_math_tools_opens_with_calculator_context(self):
        created = []

        class StrictMathToolsDialog:
            def __init__(
                self,
                parent,
                *,
                initial_function,
                text,
                theme_name,
            ):
                self.parent = parent
                self.initial_function = initial_function
                self.text = text
                self.theme_name = theme_name
                self.was_shown = False
                created.append(self)

            def show(self):
                self.was_shown = True

        module = types.SimpleNamespace(MathToolsDialog=StrictMathToolsDialog)
        self.calculator.set_function_text("sin(x)")
        self.window.change_language("中文（简体）")
        self.window.apply_theme("Dark")
        with patch.dict("sys.modules", {"qt_math_tools": module}):
            dialog = self.window.show_math_tools()

        self.assertIs(dialog, created[0])
        self.assertIs(dialog.parent, self.window)
        self.assertEqual(dialog.initial_function, "sin(x)")
        self.assertIs(dialog.text, self.window.text)
        self.assertEqual(dialog.theme_name, "Dark")
        self.assertTrue(dialog.was_shown)


class QtAppTests(unittest.TestCase):
    def test_main_constructs_shows_and_enters_event_loop(self):
        import qt_app

        fake_app = MagicMock()
        fake_app.exec.return_value = 17
        fake_window = MagicMock()
        with patch.object(qt_app.QApplication, "instance", return_value=fake_app), patch.object(
            qt_app, "IntegralCalculatorWindow", return_value=fake_window
        ), patch.object(qt_app, "start_warm_up") as start_warm_up:
            self.assertEqual(qt_app.main(), 17)
        fake_app.setApplicationName.assert_called_once_with("Integral Calculator")
        fake_window.show.assert_called_once_with()
        start_warm_up.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
