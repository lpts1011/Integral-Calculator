"""PySide6 main window and shared calculator workflows."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSplitter,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from i18n import INSTRUCTIONS, ui_text
from qt_dialogs import (
    show_steps_dialog,
    show_usage_dialog,
)
from qt_async import run_in_background
from qt_history_dialog import HistoryDialog
from qt_integral_tab import IntegralTab
from qt_plot import QtPlotWidget
from qt_result_workspace import ResultWorkspace
from theme_utils import THEMES


EXAMPLES = (
    {"label": "∫₀¹ x² dx", "function": "x^2", "lower": "0", "upper": "1"},
    {"label": "∫ sin(x) dx", "function": "sin(x)", "lower": "", "upper": ""},
    {
        "label": "∫₀^π sin(20x) dx  ·  Adaptive Simpson",
        "function": "sin(20*x)",
        "lower": "0",
        "upper": "pi",
        "method": "Adaptive Simpson",
    },
    {"label": "∫₀¹ a·x dx  ·  a=2", "function": "a*x", "parameters": "a=2", "lower": "0", "upper": "1"},
    {"label": "∫₁^∞ 1/x² dx", "function": "1/x^2", "lower": "1", "upper": "inf"},
)

HISTORY_LIMIT = 500


def build_steps_for_record(
    record: dict[str, Any] | None, table: dict[str, str] | None = None
) -> str:
    """Load the optional textual step builder only when it is requested."""
    from step_explainer import build_steps_for_record as build_steps

    return build_steps(record, table)


class ExampleDialog(QDialog):
    """Small example gallery that fills the calculator."""

    def __init__(
        self,
        parent: QWidget,
        title: str,
        apply_text: str,
        on_apply: Callable[[dict[str, Any]], None],
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(title)
        self.resize(520, 300)
        self.examples = tuple(dict(example) for example in EXAMPLES)

        self.examples_list = QListWidget(self)
        self.examples_list.addItems(
            str(example["label"]) for example in self.examples
        )
        self.examples_list.setCurrentRow(0)
        self.apply_button = QPushButton(apply_text, self)

        layout = QVBoxLayout(self)
        layout.addWidget(self.examples_list, stretch=1)
        layout.addWidget(self.apply_button, alignment=Qt.AlignmentFlag.AlignRight)

        def apply_current() -> None:
            row = self.examples_list.currentRow()
            if row < 0 or row >= len(self.examples):
                return
            on_apply(dict(self.examples[row]))
            self.accept()

        self.apply_button.clicked.connect(apply_current)
        self.examples_list.itemDoubleClicked.connect(
            lambda _item: apply_current()
        )


class IntegralCalculatorWindow(QMainWindow):
    """Own the toolbar, graph, steps, history, and results around the calculator."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        tab_factory: Callable[[QWidget], QWidget] | None = None,
        panel_factory: Callable[..., Any] | None = None,
        plot_factory: Callable[[QWidget], QWidget] = QtPlotWidget,
        result_workspace_factory: Callable[[QWidget], QWidget] = ResultWorkspace,
    ) -> None:
        super().__init__(parent)
        self.history: list[dict[str, Any]] = []
        self.last_record: dict[str, Any] | None = None
        self.theme_name = "Light"
        self.theme = THEMES[self.theme_name]
        self.language = "English"
        self.text = ui_text(self.language)
        self._example_dialogs: set[ExampleDialog] = set()
        self._math_tools_dialogs: set[QDialog] = set()
        self.math_keyboard = None
        self._math_keyboard_positioned = False

        self.resize(1280, 820)
        self._build_toolbars()
        self._build_workspace(
            tab_factory,
            panel_factory,
            plot_factory,
            result_workspace_factory,
        )
        self._connect_workflows()
        self.change_language(self.language)  # Also applies the theme.

    def _build_toolbars(self) -> None:
        self.toolbar = QToolBar("Calculator Actions", self)
        self.toolbar.setMovable(False)
        self.toolbar.setFloatable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        self.usage_button = QPushButton(self)
        self.examples_button = QPushButton(self)
        self.math_keyboard_button = QPushButton(self)
        self.math_keyboard_button.setCheckable(True)
        self.math_keyboard_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.steps_button = QPushButton(self)
        self.history_button = QPushButton(self)
        self.history_button.setObjectName("historyButton")
        self.math_tools_button = QPushButton(self)
        self.language_label = QLabel(self)
        self.language_combo = QComboBox(self)
        self.language_combo.addItems(INSTRUCTIONS.keys())
        self.theme_label = QLabel(self)
        self.theme_combo = QComboBox(self)
        for name in THEMES:
            self.theme_combo.addItem(name, name)

        toolbar_widgets = (
            self.usage_button,
            self.examples_button,
            self.math_keyboard_button,
            self.steps_button,
            self.history_button,
            self.math_tools_button,
            self.language_label,
            self.language_combo,
            self.theme_label,
            self.theme_combo,
        )
        for widget in toolbar_widgets:
            self.toolbar.addWidget(widget)

    def _build_workspace(
        self,
        tab_factory: Callable[[str, QWidget], QWidget] | None,
        panel_factory: Callable[..., Any] | None,
        plot_factory: Callable[[QWidget], QWidget],
        result_workspace_factory: Callable[[QWidget], QWidget],
    ) -> None:
        central = QWidget(self)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(8, 8, 8, 8)
        self.workspace = QSplitter(Qt.Orientation.Horizontal, central)
        central_layout.addWidget(self.workspace)
        self.setCentralWidget(central)

        # Inputs, buttons and results stack at their natural heights with no
        # stretch between them; spare height collects under the results.
        self.left_workspace = QWidget(self.workspace)
        self.left_workspace.setObjectName("leftWorkspace")
        left_layout = QVBoxLayout(self.left_workspace)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        if tab_factory is not None:
            self.calculator = tab_factory(self.left_workspace)
        else:
            options: dict[str, Any] = {"text": self.text}
            if panel_factory is not None:
                options["panel_factory"] = panel_factory
            self.calculator = IntegralTab(self.left_workspace, **options)
        self.result_workspace = result_workspace_factory(self.left_workspace)
        left_layout.addWidget(self.calculator)
        left_layout.addWidget(self.result_workspace)
        left_layout.addStretch(1)

        self.right_panel = QWidget(self.workspace)
        right_layout = QVBoxLayout(self.right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.plot_widget = plot_factory(self.right_panel)
        # The Integration Steps of the latest result sit under the graph;
        # earlier results are one click away in the History window.
        self.steps_view = getattr(self.result_workspace, "steps_view", None)
        if self.steps_view is None:
            self.steps_view = QWidget()
        right_layout.addWidget(self.plot_widget, stretch=3)
        right_layout.addWidget(self.steps_view, stretch=2)

        self.history_list = QListWidget()
        self.history_dialog = HistoryDialog(self, self.history_list)

        self.workspace.addWidget(self.left_workspace)
        self.workspace.addWidget(self.right_panel)
        self.workspace.setStretchFactor(0, 3)
        self.workspace.setStretchFactor(1, 2)

    def _connect_workflows(self) -> None:
        self.usage_button.clicked.connect(self.show_usage_instructions)
        self.examples_button.clicked.connect(self.show_examples)
        self.math_keyboard_button.toggled.connect(self.set_math_keyboard_visible)
        self.steps_button.clicked.connect(self.show_steps)
        self.history_button.clicked.connect(self.show_history)
        self.math_tools_button.clicked.connect(self.show_math_tools)
        self.language_combo.currentTextChanged.connect(self.change_language)
        self.theme_combo.currentIndexChanged.connect(
            lambda _index: self.apply_theme(self.theme_combo.currentData())
        )
        self.history_list.itemClicked.connect(
            lambda item: self.refill_history_row(self.history_list.row(item))
        )
        self.history_list.itemDoubleClicked.connect(
            lambda item: self.refill_and_compute_history_row(
                self.history_list.row(item)
            )
        )
        self.calculator.history_record.connect(self.add_history)
        self.calculator.plot_requested.connect(self.plot_function)
        self.calculator.plot_clear_requested.connect(self.clear_plot)
        self.calculator.reset_requested.connect(self.reset_inputs)
        self.calculator.animation_requested.connect(self.toggle_area_animation)
        self.calculator.animation_stop_requested.connect(self.plot_widget.stop_area_animation)
        self.plot_widget.animation_state_changed.connect(self.calculator.set_animation_state)
        self.calculator.animation_speed_changed.connect(self.plot_widget.set_animation_speed)
        self.plot_widget.set_animation_speed(self.calculator.animation_speed)

    def add_history(self, record: dict[str, Any]) -> None:
        self.history.append(record)
        self.history_list.addItem(str(record.get("display", "")))
        # Records can hold method-comparison tables; keep a long session bounded.
        while len(self.history) > HISTORY_LIMIT:
            self.history.pop(0)
            self.history_list.takeItem(0)
        self._show_record(record)

    def _show_record(self, record: dict[str, Any] | None) -> None:
        self.last_record = record
        self.result_workspace.set_record(record)

    def show_history(self) -> HistoryDialog:
        dialog = self.history_dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def refill_history_row(self, row: int) -> dict[str, Any] | None:
        if row < 0 or row >= len(self.history):
            return None
        record = self.history[row]
        self.calculator.refill(record)
        self._show_record(record)
        return record

    def refill_and_compute_history_row(self, row: int) -> None:
        if self.refill_history_row(row) is not None:
            self.calculator.calculate()

    def plot_function(
        self,
        function: str,
        lower: float,
        upper: float,
        split_points: object = None,
    ) -> None:
        self.plot_widget.plot_function(function, lower, upper, split_points)
        self.calculator.set_animation_available(self.plot_widget.has_plot())

    def clear_plot(self) -> None:
        self.plot_widget.clear()
        self.calculator.set_animation_available(False)

    def toggle_area_animation(self) -> None:
        """Play the area sweep for the shown result, or stop it while it plays."""
        if self.plot_widget.animation_state == "playing":
            self.plot_widget.stop_area_animation()
        elif self.calculator.animation_total is not None:
            self.plot_widget.play_area_animation(self.calculator.animation_total)

    def _ensure_math_keyboard(self):
        if self.math_keyboard is not None:
            return self.math_keyboard

        from qt_math_keyboard import MathKeyboardWindow

        keyboard = MathKeyboardWindow(self)
        keyboard.close_requested.connect(
            lambda: self.math_keyboard_button.setChecked(False)
        )
        keyboard.insert_requested.connect(self.insert_math_at_cursor)
        keyboard.command_requested.connect(self.dispatch_math_command)
        keyboard.set_title(str(self.text.get("math_keyboard", "Math Keyboard")))
        self.math_keyboard = keyboard
        return keyboard

    def set_math_keyboard_visible(self, visible: bool) -> None:
        if not visible:
            if self.math_keyboard is not None:
                self.math_keyboard.hide()
            return
        keyboard = self._ensure_math_keyboard()
        if not self._math_keyboard_positioned:
            keyboard_size = keyboard.size()
            calculator = self.frameGeometry()
            x = calculator.x() + max(16, (calculator.width() - keyboard_size.width()) // 2)
            y = calculator.y() + 72
            keyboard.move(x, y)
            self._math_keyboard_positioned = True
        keyboard.show()
        keyboard.raise_()

    def insert_math_at_cursor(self, latex: str) -> None:
        self.calculator.insert_at_cursor(str(latex))

    def dispatch_math_command(self, command: str) -> None:
        self.calculator.dispatch_editor_command(str(command))

    def show_steps(self):
        """Build the steps in the background (symbolic work can take a while)
        and open them in a dialog when they are ready."""
        record = self.last_record
        table = self.text.get("message_text")
        title = str(self.text.get("show_steps", "Show Steps"))
        copy_label = str(self.text.get("copy", "Copy"))
        self.result_workspace.scroll_to_steps()

        def present(content: object) -> None:
            show_steps_dialog(self, title, str(content), copy_label)

        def failed(error: Exception) -> None:
            from error_utils import translate_message

            present(translate_message(str(error), table))

        return run_in_background(
            QThreadPool.globalInstance(),
            lambda: build_steps_for_record(record, table),
            on_result=present,
            on_error=failed,
        )

    def show_examples(self) -> ExampleDialog:
        dialog = ExampleDialog(
            self,
            str(self.text.get("examples", "Examples")),
            str(self.text.get("use_example", "Use Example")),
            self.apply_example,
        )
        self._example_dialogs.add(dialog)
        dialog.destroyed.connect(lambda: self._example_dialogs.discard(dialog))
        dialog.show()
        return dialog

    def apply_example(self, example: dict[str, Any]) -> None:
        calculator = self.calculator
        calculator.set_function_text(example.get("function", ""))
        calculator.set_parameter_text(example.get("parameters", ""))
        calculator.lower.set_text(example.get("lower", ""))
        calculator.upper.set_text(example.get("upper", ""))
        calculator.set_method(example.get("method", "Auto"))

    def show_usage_instructions(self) -> str:
        content = "\n".join(INSTRUCTIONS.get(self.language, INSTRUCTIONS["English"]))
        show_usage_dialog(
            self,
            str(self.text["usage"]),
            content,
            str(self.text.get("copy", "Copy")),
        )
        return content

    def show_math_tools(self):
        from qt_math_tools import MathToolsDialog

        initial_function = self.calculator.get_function_text()
        dialog = MathToolsDialog(
            self,
            initial_function=initial_function,
            text=self.text,
            theme_name=self.theme_name,
        )
        if hasattr(dialog, "show"):
            dialog.show()
        if isinstance(dialog, QDialog):
            self._math_tools_dialogs.add(dialog)
            dialog.destroyed.connect(
                lambda: self._math_tools_dialogs.discard(dialog)
            )
        return dialog

    def change_language(self, language: str) -> None:
        if language not in INSTRUCTIONS:
            language = "English"
        self.language = language
        self.text = ui_text(language)
        self.setWindowTitle(str(self.text["title"]))
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentText(language)
        self.language_combo.blockSignals(False)

        self.usage_button.setText(str(self.text["usage"]))
        self.examples_button.setText(str(self.text.get("examples", "Examples")))
        keyboard_text = str(self.text.get("math_keyboard", "Math Keyboard"))
        self.math_keyboard_button.setText(keyboard_text)
        if self.math_keyboard is not None:
            self.math_keyboard.set_title(keyboard_text)
        self.steps_button.setText(str(self.text.get("show_steps", "Show Steps")))
        self.history_button.setText(str(self.text.get("history", "History")))
        self.math_tools_button.setText(
            str(self.text.get("math_tools", "Math Tools"))
        )
        self.language_label.setText(str(self.text["language"]))
        self.theme_label.setText(str(self.text["theme"]))
        for index, name in enumerate(THEMES):
            self.theme_combo.setItemText(index, str(self.text.get(f"theme_{name.lower()}", name)))
        self.plot_widget.set_labels(self.text)
        self.history_dialog.set_text(
            str(self.text.get("history", "History")),
            str(self.text.get("history_tip", "")),
        )
        self.result_workspace.set_text(self.text)
        self.calculator.set_language(self.text)
        self._retranslate_history()
        for dialog in list(self._math_tools_dialogs):
            setter = getattr(dialog, "set_text", None)
            if setter is not None:
                setter(self.text)
        self.apply_theme(self.theme_name)

    def _retranslate_history(self) -> None:
        """Show the earlier calculations in the language now chosen."""
        from qt_integral_tab import history_label

        for row, record in enumerate(self.history):
            template = record.get("display_template")
            item = self.history_list.item(row)
            if template is None or item is None:
                continue
            record["display"] = history_label(str(template), self.text)
            item.setText(record["display"])

    def apply_theme(self, theme_name: str) -> None:
        self.theme_name = theme_name if theme_name in THEMES else "Light"
        self.theme = THEMES[self.theme_name]
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(self.theme_name))
        self.theme_combo.blockSignals(False)
        for dialog in list(self._math_tools_dialogs):
            setter = getattr(dialog, "set_theme", None)
            if setter is not None:
                setter(self.theme_name)
        t = self.theme
        self.setStyleSheet(
            f"""
            QMainWindow, QWidget {{ background: {t['bg']}; color: {t['fg']}; }}
            QToolBar {{ background: {t['panel']}; border: 0; spacing: 5px; padding: 3px; }}
            QTabWidget::pane {{ border: 1px solid {t['grid']}; background: {t['panel']}; }}
            QTabBar::tab {{ background: {t['panel']}; color: {t['fg']}; padding: 7px 12px; }}
            QTabBar::tab:selected {{ background: {t['entry_bg']}; border-bottom: 2px solid {t['accent']}; }}
            QPushButton {{ background: {t['button_bg']}; color: {t['button_fg']}; border: 1px solid {t['grid']}; padding: 5px 9px; }}
            QPushButton:hover {{ border-color: {t['accent']}; }}
            QPushButton:checked {{ border-color: {t['accent']}; background: {t['entry_bg']}; }}
            QDialog#mathKeyboardWindow {{ background: {t['panel']}; }}
            QDialog#mathKeyboardWindow QToolButton {{ background: {t['entry_bg']}; color: {t['entry_fg']}; border: 1px solid {t['grid']}; padding: 4px; }}
            QDialog#mathKeyboardWindow QToolButton:hover {{ border-color: {t['accent']}; }}
            QComboBox, QListWidget {{ background: {t['entry_bg']}; color: {t['entry_fg']}; border: 1px solid {t['grid']}; padding: 3px; }}
            QProgressBar {{ border: 1px solid {t['grid']}; background: {t['panel']}; text-align: center; }}
            QProgressBar::chunk {{ background: {t['accent']}; }}
            """
        )
        self.plot_widget.set_theme(self.theme)
        self.result_workspace.set_theme(self.theme_name)
        self.calculator.math_panel.set_theme(self.theme_name)

    def reset_inputs(self) -> None:
        signals_were_blocked = self.calculator.blockSignals(True)
        try:
            self.calculator.reset()
        finally:
            self.calculator.blockSignals(signals_were_blocked)
        self.history.clear()
        self.history_list.clear()
        self.clear_plot()
        self.last_record = None
        self.result_workspace.clear()


__all__ = [
    "EXAMPLES",
    "ExampleDialog",
    "IntegralCalculatorWindow",
]
