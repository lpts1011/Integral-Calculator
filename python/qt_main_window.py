"""PySide6 main window and shared calculator workflows."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from i18n import INSTRUCTIONS, ui_text
from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from qt_async import run_in_background
from qt_dialogs import (
    show_steps_dialog,
    show_usage_dialog,
)
from qt_history_dialog import HistoryDialog
from qt_icons import toolbar_icon
from qt_integral_tab import IntegralTab
from qt_plot import QtPlotWidget
from qt_result_workspace import ResultWorkspace
from qt_style import apply_palette, stylesheet
from theme_utils import CLASSIC, THEMES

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
    {
        "label": "∫₀¹ a·x dx  ·  a=2",
        "function": "a*x",
        "parameters": "a=2",
        "lower": "0",
        "upper": "1",
    },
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
        self.examples_list.addItems(str(example["label"]) for example in self.examples)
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
        self.examples_list.itemDoubleClicked.connect(lambda _item: apply_current())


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
        self.theme_name = CLASSIC
        self.theme = THEMES[self.theme_name]
        self.language = "English"
        self.text = ui_text(self.language)
        self._example_dialogs: set[ExampleDialog] = set()
        self._math_tools_dialogs: set[QDialog] = set()
        self.math_keyboard = None
        self._busy = False
        self._math_keyboard_positioned = False

        self.resize(1280, 820)
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_workspace(
            tab_factory,
            panel_factory,
            plot_factory,
            result_workspace_factory,
        )
        self._build_status_bar()
        self._connect_workflows()
        self.change_language(self.language)  # Also applies the theme.

    def _new_action(
        self,
        *,
        checkable: bool = False,
        shortcuts: tuple[QKeySequence | QKeySequence.StandardKey | str, ...] = (),
        role: QAction.MenuRole = QAction.MenuRole.NoRole,
    ) -> QAction:
        """Create an action; its label comes from change_language."""
        action = QAction(self)
        action.setCheckable(checkable)
        if shortcuts:
            action.setShortcuts([QKeySequence(shortcut) for shortcut in shortcuts])
        action.setMenuRole(role)
        return action

    def _build_actions(self) -> None:
        standard = QKeySequence.StandardKey
        self.reset_action = self._new_action()
        self.save_graph_action = self._new_action(shortcuts=("Ctrl+S",))
        self.quit_action = self._new_action(
            shortcuts=(standard.Quit,), role=QAction.MenuRole.QuitRole
        )
        self.steps_action = self._new_action()
        self.history_action = self._new_action(shortcuts=("Ctrl+Shift+H",))
        self.math_keyboard_action = self._new_action(checkable=True, shortcuts=("Ctrl+K",))
        self.math_tools_action = self._new_action()
        self.examples_action = self._new_action()
        self.usage_action = self._new_action(shortcuts=(standard.HelpContents,))
        self.about_action = self._new_action(role=QAction.MenuRole.AboutRole)
        self.help_action = self._new_action()
        # Calculate has a button already; the shortcut works from any field.
        self.calculate_action = self._new_action(shortcuts=("Ctrl+Return", "Ctrl+Enter"))
        self.addAction(self.calculate_action)

        self.language_group = QActionGroup(self)
        self.language_actions: dict[str, QAction] = {}
        for language in INSTRUCTIONS:
            action = self._new_action(checkable=True)
            action.setText(language)  # Each language is named in its own words.
            action.setData(language)
            self.language_group.addAction(action)
            self.language_actions[language] = action

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()
        self.file_menu = menu_bar.addMenu("")
        self.file_menu.addActions([self.reset_action, self.save_graph_action])
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.quit_action)

        self.view_menu = menu_bar.addMenu("")
        self.view_menu.addActions(
            [self.steps_action, self.history_action, self.math_keyboard_action]
        )
        self.view_menu.addSeparator()
        self.language_menu = self.view_menu.addMenu("")
        self.language_menu.addActions(list(self.language_actions.values()))

        self.tools_menu = menu_bar.addMenu("")
        self.tools_menu.addActions([self.math_tools_action, self.examples_action])

        self.help_menu = menu_bar.addMenu("")
        self.help_menu.addActions([self.usage_action, self.about_action])

    def _build_toolbar(self) -> None:
        self.toolbar = QToolBar("Calculator Actions", self)
        self.toolbar.setObjectName("mainToolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setFloatable(False)
        self.toolbar.setIconSize(QSize(18, 18))
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)
        self.toolbar.addActions(
            [
                self.math_keyboard_action,
                self.steps_action,
                self.history_action,
                self.math_tools_action,
                self.examples_action,
            ]
        )
        spacer = QWidget(self.toolbar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer)
        self.toolbar.addAction(self.help_action)
        for action in self.toolbar.actions():
            button = self.toolbar.widgetForAction(action)
            if isinstance(button, QToolButton):
                # Toolbar clicks keep the cursor in the math editor.
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_actions = {
            "keyboard": self.math_keyboard_action,
            "steps": self.steps_action,
            "history": self.history_action,
            "tools": self.math_tools_action,
            "examples": self.examples_action,
            "help": self.help_action,
        }
        for icon_name, action in self._icon_actions.items():
            action.setIcon(toolbar_icon(icon_name))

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

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.status_label = QLabel()
        self.method_label = QLabel()
        self.method_label.setMaximumWidth(220)
        self.time_label = QLabel()
        bar.addWidget(self.status_label, 1)
        bar.addPermanentWidget(self.method_label)
        bar.addPermanentWidget(self.time_label)

    def _status_text(self) -> str:
        if self._busy:
            return str(self.text.get("status_calculating", "Calculating…"))
        return str(self.text.get("status_ready", "Ready"))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.status_label.setText(self._status_text())
        if busy:
            method = self.calculator.method_text()
            self.method_label.setText(
                self.method_label.fontMetrics().elidedText(method, Qt.ElideRight, 210)
            )
            self.time_label.clear()
            return
        seconds = self.calculator.elapsed_seconds()
        if seconds is not None:
            template = str(self.text.get("status_seconds", "{seconds:.2f} s"))
            self.time_label.setText(template.format(seconds=seconds))

    def _connect_workflows(self) -> None:
        self.calculator.busy_changed.connect(self._set_busy)
        self.reset_action.triggered.connect(self.reset_inputs)
        self.save_graph_action.triggered.connect(self.save_graph)
        self.quit_action.triggered.connect(self.close)
        self.usage_action.triggered.connect(self.show_usage_instructions)
        self.about_action.triggered.connect(self.show_about)
        self.help_action.triggered.connect(self.show_usage_instructions)
        self.examples_action.triggered.connect(self.show_examples)
        self.math_keyboard_action.toggled.connect(self.set_math_keyboard_visible)
        self.steps_action.triggered.connect(self.show_steps)
        self.history_action.triggered.connect(self.show_history)
        self.math_tools_action.triggered.connect(self.show_math_tools)
        self.calculate_action.triggered.connect(lambda: self.calculator.calculate())
        self.language_group.triggered.connect(lambda action: self.change_language(action.data()))
        self.history_list.itemClicked.connect(
            lambda item: self.refill_history_row(self.history_list.row(item))
        )
        self.history_list.itemDoubleClicked.connect(
            lambda item: self.refill_and_compute_history_row(self.history_list.row(item))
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
        keyboard.close_requested.connect(lambda: self.math_keyboard_action.setChecked(False))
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

    def show_about(self) -> str:
        from app_version import app_version

        template = str(self.text.get("about_text", "Version {version}"))
        content = template.format(version=app_version() or "?")
        QMessageBox.about(self, str(self.text.get("about", "About")), content)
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
            dialog.destroyed.connect(lambda: self._math_tools_dialogs.discard(dialog))
        return dialog

    def change_language(self, language: str) -> None:
        if language not in INSTRUCTIONS:
            language = "English"
        self.language = language
        self.text = ui_text(language)
        self.setWindowTitle(str(self.text["title"]))
        self.language_actions[language].setChecked(True)
        self.status_label.setText(self._status_text())

        def label(key: str, default: str) -> str:
            return str(self.text.get(key, default))

        self.file_menu.setTitle(label("menu_file", "&File"))
        self.view_menu.setTitle(label("menu_view", "&View"))
        self.tools_menu.setTitle(label("menu_tools", "&Tools"))
        self.help_menu.setTitle(label("menu_help", "&Help"))
        self.language_menu.setTitle(label("language_menu", "Language"))
        self.reset_action.setText(label("reset", "Reset"))
        self.save_graph_action.setText(label("save_graph", "Save Graph…"))
        self.quit_action.setText(label("quit", "Quit"))
        self.usage_action.setText(label("usage", "Usage Instructions"))
        self.help_action.setText(label("help", "Help"))
        self.about_action.setText(label("about", "About Integral Calculator"))
        self.examples_action.setText(label("examples", "Examples"))
        keyboard_text = label("math_keyboard", "Math Keyboard")
        self.math_keyboard_action.setText(keyboard_text)
        if self.math_keyboard is not None:
            self.math_keyboard.set_title(keyboard_text)
        self.steps_action.setText(label("show_steps", "Show Steps"))
        self.history_action.setText(label("history", "History"))
        self.math_tools_action.setText(label("math_tools", "Math Tools"))
        self.calculate_action.setText(label("calculate", "Calculate"))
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
        self.apply_theme()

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

    def apply_theme(self) -> None:
        self.theme = THEMES[self.theme_name]
        for dialog in list(self._math_tools_dialogs):
            setter = getattr(dialog, "set_theme", None)
            if setter is not None:
                setter(self.theme_name)
        # The palette goes first: setting the style sheet re-polishes every
        # widget, and that is when open windows pick up the new text colours.
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_palette(app, self.theme)
        self.setStyleSheet(stylesheet(self.theme))
        self.plot_widget.set_theme(self.theme)
        self.result_workspace.set_theme(self.theme_name)
        self.calculator.math_panel.set_theme(self.theme_name)

    def save_graph(self) -> None:
        """Open the graph's own Save dialog (PNG, SVG, PDF, …)."""
        toolbar = getattr(self.plot_widget, "toolbar", None)
        if toolbar is not None:
            toolbar.save_figure()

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
