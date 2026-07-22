"""PySide6 main window and shared calculator workflows."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from examples import EXAMPLES
from i18n import INSTRUCTIONS, ui_text
from interactive_values import numeric_parameters, plain_text, replace_parameter, snap_text
from parameter_utils import assignment_texts
from PySide6.QtCore import QSettings, QSize, Qt, QThreadPool
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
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
from qt_parameter_sliders import ParameterSliders
from qt_plot import QtPlotWidget
from qt_result_workspace import ResultWorkspace
from qt_style import apply_palette, stylesheet
from theme_utils import CLASSIC, THEMES
from variable_names import swap_prose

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

        vboxMain = QVBoxLayout(self)
        vboxMain.addWidget(self.examples_list, stretch=1)
        vboxMain.addWidget(self.apply_button, alignment=Qt.AlignmentFlag.AlignRight)

        def apply_current() -> None:
            nRow = self.examples_list.currentRow()
            if nRow < 0 or nRow >= len(self.examples):
                return
            on_apply(dict(self.examples[nRow]))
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
        settings: QSettings | None = None,
    ) -> None:
        super().__init__(parent)
        # Where the Simple/Complex choice is kept; None keeps it for this window only.
        self.settings = settings
        self.history: list[dict[str, Any]] = []
        self.last_record: dict[str, Any] | None = None
        self.theme_name = CLASSIC
        self.theme = THEMES[self.theme_name]
        self.language = "English"
        self.text = ui_text(self.language)
        self.m_setExamples: set[ExampleDialog] = set()
        self.math_keyboard = None
        self.m_bBusy = False
        self.m_bKeyboardPlaced = False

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
        if self.settings is not None and self.settings.value("mode") == "complex":
            self.mode_action.setChecked(True)

    def _new_action(
        self,
        *,
        checkable: bool = False,
        shortcuts: tuple[QKeySequence | QKeySequence.StandardKey | str, ...] = (),
        role: QAction.MenuRole = QAction.MenuRole.NoRole,
    ) -> QAction:
        """Create an action; its label comes from change_language."""
        actItem = QAction(self)
        actItem.setCheckable(checkable)
        if shortcuts:
            actItem.setShortcuts([QKeySequence(keyShortcut) for keyShortcut in shortcuts])
        actItem.setMenuRole(role)
        return actItem

    def _build_actions(self) -> None:
        keyStd = QKeySequence.StandardKey
        self.reset_action = self._new_action()
        self.save_graph_action = self._new_action(shortcuts=("Ctrl+S",))
        self.quit_action = self._new_action(
            shortcuts=(keyStd.Quit,), role=QAction.MenuRole.QuitRole
        )
        self.steps_action = self._new_action()
        self.history_action = self._new_action(shortcuts=("Ctrl+Shift+H",))
        self.math_keyboard_action = self._new_action(checkable=True, shortcuts=("Ctrl+K",))
        self.examples_action = self._new_action()
        self.usage_action = self._new_action(shortcuts=(keyStd.HelpContents,))
        self.about_action = self._new_action(role=QAction.MenuRole.AboutRole)
        self.help_action = self._new_action()
        # Simple mode is Auto; complex mode lets the user pick the engine or method.
        self.mode_action = self._new_action(checkable=True, shortcuts=("Ctrl+Shift+M",))
        # Calculate has a button already; the shortcut works from any field.
        self.calculate_action = self._new_action(shortcuts=("Ctrl+Return", "Ctrl+Enter"))
        self.addAction(self.calculate_action)

    def _build_menus(self) -> None:
        mnuBar = self.menuBar()
        self.file_menu = mnuBar.addMenu("")
        self.file_menu.addActions([self.reset_action, self.save_graph_action])
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.quit_action)

        self.view_menu = mnuBar.addMenu("")
        self.view_menu.addActions(
            [self.steps_action, self.history_action, self.math_keyboard_action]
        )
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.mode_action)

        self.help_menu = mnuBar.addMenu("")
        self.help_menu.addActions([self.examples_action, self.usage_action, self.about_action])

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
                self.history_action,
                self.examples_action,
                self.mode_action,
            ]
        )
        wndSpacer = QWidget(self.toolbar)
        wndSpacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(wndSpacer)
        self.toolbar.addAction(self.help_action)
        for actItem in self.toolbar.actions():
            btnTool = self.toolbar.widgetForAction(actItem)
            if isinstance(btnTool, QToolButton):
                # Toolbar clicks keep the cursor in the math editor.
                btnTool.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_actions = {
            "keyboard": self.math_keyboard_action,
            "steps": self.steps_action,
            "history": self.history_action,
            "examples": self.examples_action,
            "help": self.help_action,
            "mode": self.mode_action,
        }
        for szIcon, actItem in self._icon_actions.items():
            actItem.setIcon(toolbar_icon(szIcon))

    def _build_workspace(
        self,
        tab_factory: Callable[[str, QWidget], QWidget] | None,
        panel_factory: Callable[..., Any] | None,
        plot_factory: Callable[[QWidget], QWidget],
        result_workspace_factory: Callable[[QWidget], QWidget],
    ) -> None:
        wndClient = QWidget(self)
        vboxClient = QVBoxLayout(wndClient)
        vboxClient.setContentsMargins(8, 8, 8, 8)
        self.workspace = QSplitter(Qt.Orientation.Horizontal, wndClient)
        vboxClient.addWidget(self.workspace)
        self.setCentralWidget(wndClient)

        # Inputs, buttons and results stack at their natural heights with no
        # stretch between them; spare height collects under the results.
        self.left_workspace = QWidget(self.workspace)
        self.left_workspace.setObjectName("leftWorkspace")
        vboxLeft = QVBoxLayout(self.left_workspace)
        vboxLeft.setContentsMargins(0, 0, 0, 0)
        vboxLeft.setSpacing(8)
        if tab_factory is not None:
            self.calculator = tab_factory(self.left_workspace)
        else:
            mapOptions: dict[str, Any] = {"text": self.text}
            if panel_factory is not None:
                mapOptions["panel_factory"] = panel_factory
            self.calculator = IntegralTab(self.left_workspace, **mapOptions)
        self.result_workspace = result_workspace_factory(self.left_workspace)
        vboxLeft.addWidget(self.calculator)
        vboxLeft.addWidget(self.result_workspace)
        vboxLeft.addStretch(1)

        self.right_panel = QWidget(self.workspace)
        vboxRight = QVBoxLayout(self.right_panel)
        vboxRight.setContentsMargins(0, 0, 0, 0)
        self.plot_widget = plot_factory(self.right_panel)
        # The Integration Steps of the latest result sit under the graph;
        # earlier results are one click away in the History window.
        self.steps_view = getattr(self.result_workspace, "steps_view", None)
        if self.steps_view is None:
            self.steps_view = QWidget()
        # A row for each parameter, under the integral that uses it.
        self.parameter_sliders = ParameterSliders(self.calculator)
        self._parameters_text = ""
        place = getattr(self.calculator, "parameter_place", None)
        if place is not None:
            place.addWidget(self.parameter_sliders)
        controls = getattr(self.calculator, "animation_panel", None)
        if controls is not None and hasattr(self.plot_widget, "add_controls"):
            self.plot_widget.add_controls(controls)
        vboxRight.addWidget(self.plot_widget, stretch=3)
        vboxRight.addWidget(self.steps_view, stretch=2)

        self.history_list = QListWidget()
        self.history_list.setWordWrap(True)
        self.history_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.history_dialog = HistoryDialog(self, self.history_list)

        # Complex mode with a long analysis can be taller than the screen.
        self.left_scroll = QScrollArea(self.workspace)
        self.left_scroll.setObjectName("leftScroll")
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.left_scroll.setWidget(self.left_workspace)
        self.workspace.addWidget(self.left_scroll)
        self.workspace.addWidget(self.right_panel)
        self.workspace.setStretchFactor(0, 3)
        self.workspace.setStretchFactor(1, 2)
        # Wide enough for the limits' labels and a value with its error.
        self.left_scroll.setMinimumWidth(494)

    def _build_status_bar(self) -> None:
        stbMain = self.statusBar()
        self.status_label = QLabel()
        self.method_label = QLabel()
        self.method_label.setMaximumWidth(220)
        self.time_label = QLabel()
        stbMain.addWidget(self.status_label, 1)
        stbMain.addPermanentWidget(self.method_label)
        stbMain.addPermanentWidget(self.time_label)

    def _status_text(self) -> str:
        if self.m_bBusy:
            return str(self.text.get("status_calculating", "Calculating…"))
        return str(self.text.get("status_ready", "Ready"))

    def _set_busy(self, busy: bool) -> None:
        self.m_bBusy = busy
        self.status_label.setText(self._status_text())
        if busy:
            szMethod = self.calculator.method_text()
            self.method_label.setText(
                self.method_label.fontMetrics().elidedText(szMethod, Qt.ElideRight, 210)
            )
            self.time_label.clear()
            return
        dblSeconds = self.calculator.elapsed_seconds()
        if dblSeconds is not None:
            szFormat = str(self.text.get("status_seconds", "{seconds:.3f} s"))
            self.time_label.setText(szFormat.format(seconds=dblSeconds))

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
        self.mode_action.toggled.connect(self.set_complex_mode)
        self.calculate_action.triggered.connect(lambda: self.calculator.calculate())
        self.history_list.itemClicked.connect(
            lambda item: self.refill_history_row(self.history_list.row(item))
        )
        self.history_list.itemDoubleClicked.connect(
            lambda item: self.refill_and_compute_history_row(self.history_list.row(item))
        )
        self.calculator.history_record.connect(self.add_history)
        # Auto's number, shown while the exact search goes on; not a history row.
        provisional = getattr(self.calculator, "provisional_record", None)
        if provisional is not None:
            provisional.connect(self._show_record)
        # The FriCAS verification box: started with the calculation, filled later.
        for signal_name, slot_name in (
            ("fricas_check_started", "expect_fricas_answer"),
            ("fricas_answer_ready", "set_fricas_answer"),
        ):
            signal = getattr(self.calculator, signal_name, None)
            slot = getattr(self.result_workspace, slot_name, None)
            if signal is not None and slot is not None:
                signal.connect(slot)
        checked = getattr(self.result_workspace, "fricas_checked", None)
        if checked is not None:
            checked.connect(self._note_fricas_check)
        self.calculator.plot_requested.connect(self.plot_function)
        self.calculator.plot_clear_requested.connect(self.clear_plot)
        # The a and b lines dragged on the graph become the limits, then a new result.
        dragged = getattr(self.plot_widget, "limits_dragged", None)
        if dragged is not None and hasattr(self.calculator, "apply_dragged_limits"):
            dragged.connect(self._limits_dragged)
        parameters = getattr(self.calculator, "parameters_text_changed", None)
        if parameters is not None:
            parameters.connect(self._parameters_changed)
            self.parameter_sliders.value_changing.connect(self._parameter_changing)
            self.parameter_sliders.value_committed.connect(self._parameter_committed)
            self.parameter_sliders.value_typed.connect(self._parameter_typed)
        stale = getattr(self.calculator, "stale_changed", None)
        if stale is not None and hasattr(self.result_workspace, "set_stale"):
            stale.connect(self.result_workspace.set_stale)
        # Complex mode: the pieces a fixed rule used, drawn over the graph.
        shapes = getattr(self.calculator, "rule_shapes_requested", None)
        overlay = getattr(self.plot_widget, "set_rule_overlay", None)
        if shapes is not None and overlay is not None:
            shapes.connect(overlay)
        self.calculator.reset_requested.connect(self.reset_inputs)
        self.calculator.animation_requested.connect(self.toggle_area_animation)
        self.calculator.animation_stop_requested.connect(self.plot_widget.stop_area_animation)
        self.plot_widget.animation_state_changed.connect(self.calculator.set_animation_state)
        self.calculator.animation_speed_changed.connect(self.plot_widget.set_animation_speed)
        self.plot_widget.set_animation_speed(self.calculator.animation_speed)

    def _parameters_changed(self, text: str) -> None:
        self._parameters_text = str(text)
        self.parameter_sliders.set_parameters(
            self._numeric(self._parameters_text), assignment_texts(self._parameters_text)
        )

    def _numeric(self, text: str) -> dict[str, float]:
        read = getattr(self.calculator, "numeric_parameters", numeric_parameters)
        return read(text)

    def _variable(self) -> str:
        name = getattr(self.calculator, "variable_name", None)
        return name() if name is not None else "x"

    def _parameter_changing(self, name: str, value: float) -> None:
        """A live preview, only while a definite integral's graph is shown."""
        has_plot = getattr(self.plot_widget, "has_plot", None)
        if has_plot is None or not has_plot():
            return
        text = replace_parameter(self._parameters_text, name, f"{value:.6g}")
        request = self.calculator.preview_request(text)
        if request is not None:
            self._name_the_axis()
            self.plot_widget.preview(*request)

    def _name_the_axis(self) -> None:
        if hasattr(self.plot_widget, "set_variable"):
            self.plot_widget.set_variable(self._variable())

    def _parameter_typed(self, name: str, value_text: str) -> None:
        """A value typed in the row, kept as written: pi stays pi."""
        text = replace_parameter(self._parameters_text, name, value_text)
        if name not in self._numeric(text):
            # Not a number: put the last good value back.
            self._parameters_changed(self._parameters_text)
            return
        self.calculator.set_parameter_text(text)
        self._parameters_text = text
        self._parameters_changed(text)
        if self.last_record is not None:
            self.calculator.recalculate()

    def _parameter_committed(self, name: str, value: float) -> None:
        minimum, maximum = self.parameter_sliders.range_of(name)
        if self.parameter_sliders.committed_by_drag():
            value_text = snap_text(value, maximum - minimum)
        else:
            # A key step is exact on purpose: 1 → 1.01 must not snap back.
            value_text = plain_text(value, maximum - minimum)
        text = replace_parameter(self._parameters_text, name, value_text)
        self.calculator.set_parameter_text(text)
        self._parameters_text = text
        self.calculator.recalculate()

    def _limits_dragged(self, lower: float, upper: float) -> None:
        axes = getattr(self.plot_widget, "axes", None)
        span = None
        if axes is not None:
            left, right = axes.get_xlim()
            span = abs(right - left)
        self.calculator.apply_dragged_limits(lower, upper, span=span)

    def set_complex_mode(self, complex_mode: bool) -> None:
        mode = "complex" if complex_mode else "simple"
        setter = getattr(self.calculator, "set_mode", None)
        if setter is not None:
            setter(mode)
        if not complex_mode and hasattr(self.plot_widget, "set_rule_overlay"):
            self.plot_widget.set_rule_overlay(None)
        if self.settings is not None:
            self.settings.setValue("mode", mode)

    def add_history(self, record: dict[str, Any]) -> None:
        self.history.append(record)
        self.history_list.addItem(str(record.get("display", "")))
        # Records can hold method-comparison tables; keep a long session bounded.
        while len(self.history) > HISTORY_LIMIT:
            self.history.pop(0)
            self.history_list.takeItem(0)
        self._show_record(record)

    def _note_fricas_check(self, record: dict[str, Any], check: dict[str, Any]) -> None:
        """Keep FriCAS's verdict with its record; note it in the newest history row."""
        record["fricas_check"] = dict(check)
        if not self.history or self.history[-1] is not record:
            return
        state = check.get("state")
        if state == "checking":
            return
        label = str(self.text.get(f"fricas_{state}", f"FriCAS: {state}"))
        note = f"  [{label} {check['text']}]" if check.get("text") else f"  [{label}]"
        record["display"] = str(record.get("display", "")) + note
        if "display_template" in record:
            record["display_template"] = str(record["display_template"]) + note
        item = self.history_list.item(self.history_list.count() - 1)
        if item is not None:
            item.setText(record["display"])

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
        self._name_the_axis()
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

        dlgKeys = MathKeyboardWindow(self)
        dlgKeys.close_requested.connect(lambda: self.math_keyboard_action.setChecked(False))
        dlgKeys.insert_requested.connect(self.insert_math_at_cursor)
        dlgKeys.command_requested.connect(self.dispatch_math_command)
        dlgKeys.set_title(str(self.text.get("math_keyboard", "Math Keyboard")))
        self.math_keyboard = dlgKeys
        return dlgKeys

    def set_math_keyboard_visible(self, visible: bool) -> None:
        if not visible:
            if self.math_keyboard is not None:
                self.math_keyboard.hide()
            return
        dlgKeys = self._ensure_math_keyboard()
        if not self.m_bKeyboardPlaced:
            sizeKeys = dlgKeys.size()
            rcClient = self.frameGeometry()
            x = rcClient.x() + max(16, (rcClient.width() - sizeKeys.width()) // 2)
            y = rcClient.y() + 72
            dlgKeys.move(x, y)
            self.m_bKeyboardPlaced = True
        dlgKeys.show()
        dlgKeys.raise_()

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

        variable = str((record or {}).get("variable") or "x")

        return run_in_background(
            QThreadPool.globalInstance(),
            lambda: swap_prose(build_steps_for_record(record, table), variable),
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
        self.m_setExamples.add(dialog)
        dialog.destroyed.connect(lambda: self.m_setExamples.discard(dialog))
        dialog.show()
        return dialog

    def apply_example(self, example: dict[str, Any]) -> None:
        calculator = self.calculator
        if hasattr(calculator, "set_variable_text"):
            calculator.set_variable_text("x")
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
        content = template.format(
            version=app_version() or "?", edition=self.text.get("edition", "")
        )
        QMessageBox.about(self, str(self.text.get("about", "About")), content)
        return content

    def change_language(self, language: str) -> None:
        if language not in INSTRUCTIONS:
            language = "English"
        self.language = language
        self.text = ui_text(language)
        self.setWindowTitle(str(self.text["title"]))
        self.status_label.setText(self._status_text())

        def label(key: str, default: str) -> str:
            return str(self.text.get(key, default))

        self.file_menu.setTitle(label("menu_file", "&File"))
        self.view_menu.setTitle(label("menu_view", "&View"))
        self.help_menu.setTitle(label("menu_help", "&Help"))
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
        self.mode_action.setText(label("complex_mode", "Complex Mode"))
        self.mode_action.setToolTip(
            label(
                "complex_mode_tip",
                "Choose the symbolic engine or the numerical method and step yourself",
            )
        )
        self.calculate_action.setText(label("calculate", "Calculate"))
        self.plot_widget.set_labels(self.text)
        self.parameter_sliders.set_text(self.text)
        self.history_dialog.set_text(
            str(self.text.get("history", "History")),
            str(self.text.get("history_tip", "")),
        )
        self.result_workspace.set_text(self.text)
        self.calculator.set_language(self.text)
        self._retranslate_history()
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
        # The palette goes first: setting the style sheet re-polishes every
        # widget, and that is when open windows pick up the new text colours.
        appMain = QApplication.instance()
        if isinstance(appMain, QApplication):
            apply_palette(appMain, self.theme)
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
        bBlocked = self.calculator.blockSignals(True)
        try:
            self.calculator.reset()
        finally:
            self.calculator.blockSignals(bBlocked)
        self.history.clear()
        self.history_list.clear()
        self.clear_plot()
        self.last_record = None
        self.result_workspace.clear()
        if hasattr(self.result_workspace, "set_stale"):
            self.result_workspace.set_stale(False)


__all__ = [
    "EXAMPLES",
    "ExampleDialog",
    "IntegralCalculatorWindow",
]
