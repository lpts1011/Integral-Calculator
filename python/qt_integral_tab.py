"""The calculator's integration screen: exact results first, numerical methods on request."""

from __future__ import annotations

import math
import re
import threading
import time
import weakref

import calculation
import engine_choice
import fricas_check
import integral_dispatcher
import symbolic_methods
from calculation import AUTO_METHOD, NUMERICAL_METHODS
from complex_mode_info import (
    ENGINE_INFO,
    METHOD_INFO,
    rank_comparison,
    rule_shapes,
    step_preview,
)
from engine_choice import ENGINE_NAMES, SYMBOLIC_ENGINES
from error_utils import friendly_error_message, is_cancellation
from i18n import ui_text
from interactive_values import numeric_parameters
from parameter_utils import assignment_texts, parameter_names
from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qt_area_animation import SPEEDS, format_speed
from qt_async import run_in_background
from qt_dialogs import show_error_dialog, show_information_dialog
from symbolic_methods import SYMBOLIC_TIMEOUT_SECONDS
from tab2_logic import compare_numerical_methods, prepare_tab2_inputs
from variable_names import swap_math, swap_prose, variable_from

import calengine as np
from math_editor.panel import MathEditorPanel
from math_editor.syntax import FieldRole

# The FriCAS check runs beside the calculation; tests replace this to hold it.
run_fricas_in_background = run_in_background

FIELDS = (
    # (attribute and field id, role, editor slot, text key, English label)
    ("upper", FieldRole.BOUND, "upper-bound", "upper", "Upper limit:"),
    ("lower", FieldRole.BOUND, "lower-bound", "lower", "Lower limit:"),
    ("function", FieldRole.EXPRESSION, "integrand", "func", "Enter target function:"),
    ("variable", FieldRole.EXPRESSION, "variable", "variable", "Integrate over this letter"),
    ("parameters", FieldRole.PARAMETERS, "parameters", "parameters", "Parameters:"),
)


# Auto shows the numerical value when the exact search takes longer than this, and
# keeps looking; quick exact answers appear without a number first.
# A pause this long in typing the function turns its new letters into parameters.
LETTERS_DELAY_MS = 500
NUMBER_FIRST_DELAY_MS = 500

# The methods whose subintervals (or samples) come from complex mode's step size Δx;
# the others choose their own steps.
STEP_METHODS = ("Trapezoidal", "Simpson", "Rectangle", "Simpson 3/8", "Monte Carlo")

_HISTORY_WORD = re.compile(r"⟦([a-z_]+)\|([^⟧]*)⟧")


def history_word(key: str, fallback: str) -> str:
    """Mark a word in a history template that follows the language setting."""
    return f"⟦{key}|{fallback}⟧"


def history_label(template: str, text: dict[str, object]) -> str:
    """Fill a history template's marked words from the interface ``text``."""
    return _HISTORY_WORD.sub(lambda match: str(text.get(match.group(1), match.group(2))), template)


def _equals(display: str) -> str:
    """Join a result to its integral without writing "= ≈"."""
    return display if display.startswith("≈") else f"= {display}"


def _same_value(text: str, value: float) -> bool:
    """True when a limit's text already stands for ``value``."""
    from parser_utils import parse_input_to_solving

    try:
        current = float(parse_input_to_solving(text))
    except Exception:
        return False
    if math.isinf(current) or math.isinf(value):
        return current == value
    return abs(current - value) <= 1e-9 * max(1.0, abs(value))


def _negated(text: str | None) -> str | None:
    """−text as the fields write it ("pi/4" → "-pi/4"), or None."""
    if not text:
        return None
    from parser_utils import parse_input_to_solving

    from solving import Float, sstr

    try:
        value = parse_input_to_solving(text)
    except Exception:
        return None
    # A decimal is written again from its value (0.37, not 0.370000000000000).
    return None if value.has(Float) else sstr(-value)


def _pv_display(pv: dict) -> str:
    """The principal value as the history shows it: 0, ln(2), or ≈ 0.04506123812."""
    if pv.get("raw"):
        from formatting import pretty_math_str
        from parser_utils import parse_input_to_solving

        try:
            return pretty_math_str(parse_input_to_solving(pv["raw"]))
        except Exception:
            return str(pv["raw"])
    return f"≈ {float(pv['value']):.10g}"


class IntegralTab(QWidget):
    """One screen for definite, indefinite, improper, and numerical integrals."""

    history_record = Signal(object)
    # Auto's numerical value while the exact search goes on: shown, not recorded.
    provisional_record = Signal(object)
    # (calc_id, answer): FriCAS's value for a definite integral, for the result box.
    fricas_answer_ready = Signal(int, object)
    fricas_check_started = Signal(int)
    busy_changed = Signal(bool)
    progress_changed = Signal(int, str)
    engine_row = Signal(int, object)
    plot_requested = Signal(str, float, float, object)
    plot_clear_requested = Signal()
    # "a=2, b=pi", whenever it changes; the window shows a row for each.
    parameters_text_changed = Signal(str)
    # Complex mode: the pieces a fixed rule integrated (complex_mode_info.Shapes).
    rule_shapes_requested = Signal(object)
    reset_requested = Signal()
    # True when the inputs were edited after the shown result was calculated.
    stale_changed = Signal(bool)
    # Show Animation was pressed: play (or stop) the area sweep on the graph.
    animation_requested = Signal()
    # A new calculation started: stop the animation of the previous result.
    animation_stop_requested = Signal()
    # The speed slider moved: a multiple of normal speed, 0.2 to 10.
    animation_speed_changed = Signal(float)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        panel_factory=MathEditorPanel,
        thread_pool: QThreadPool | None = None,
        text: dict[str, object] | None = None,
    ) -> None:
        super().__init__(parent)
        self.text = dict(text or ui_text("English"))
        self.thread_pool = thread_pool or QThreadPool.globalInstance()
        self.cancel_event = threading.Event()
        # A drag or slider release during a calculation: stop it and start again.
        self._restart_pending = False
        self.calc_id = 0
        self._comparison = None
        self.engine_row.connect(self._add_engine_row)
        self.progress_changed.connect(self._progress)
        self._fricas_cancel: threading.Event | None = None
        self._fricas_pending = False
        self.worker_running = False
        self.start_time: float | None = None
        self.end_time: float | None = None
        self.m_setComparisons: set[QDialog] = set()
        # Number first: the calculation whose exact result is still awaited, what
        # to integrate numerically for it, and the number shown meanwhile.
        self._awaiting_exact: int | None = None
        self._number_request: tuple[str, dict[str, str]] | None = None
        self._provisional: dict[str, object] | None = None
        self._number_timer = QTimer(self)
        self._number_timer.setSingleShot(True)
        self._number_timer.setInterval(NUMBER_FIRST_DELAY_MS)
        self._number_timer.timeout.connect(self._show_number_first)

        self.math_panel = panel_factory(self)
        for szName, role, szSlot, szKey, szDefault in FIELDS:
            edtMath = self.math_panel.create_field(
                szName,
                role,
                "x" if szName == "variable" else "",
                label=self._t(szKey, szDefault),
                slot=szSlot,
            )
            edtMath.submitted.connect(self.calculate)
            setattr(self, szName, edtMath)
        self.math_panel.setMinimumHeight(150)
        # The letters in the function become parameters once typing pauses.
        self._remembered_values: dict[str, str] = {}
        self._calculated_inputs: tuple[str, ...] | None = None
        self._stale = False
        self._letters_timer = QTimer(self)
        self._letters_timer.setSingleShot(True)
        self._letters_timer.setInterval(LETTERS_DELAY_MS)
        self._letters_timer.timeout.connect(self.follow_letters)
        if hasattr(self.math_panel, "content_height_changed"):
            # Fit the editor to its rendered fields, so no blank band is left
            # under them and nothing is clipped when they wrap.
            self.math_panel.content_height_changed.connect(self._fit_math_panel)

        self.calculate_button = QPushButton(self)
        self.calculate_button.setObjectName("primaryButton")
        self.reset_button = QPushButton(self)
        self.options_button = QPushButton(self)
        self.options_button.setCheckable(True)
        self.calculate_button.clicked.connect(self.calculate)
        self.reset_button.clicked.connect(self.reset_requested.emit)

        self.method_label = QLabel(self)
        self.method_combo = QComboBox(self)
        self.method_combo.addItems((AUTO_METHOD, *NUMERICAL_METHODS))
        self.compare_button = QPushButton(self)
        self.compare_button.clicked.connect(self.compare_methods)
        self.options_panel = QWidget(self)
        hboxOptions = QHBoxLayout(self.options_panel)
        hboxOptions.setContentsMargins(0, 0, 0, 0)
        hboxOptions.addWidget(self.method_label)
        hboxOptions.addWidget(self.method_combo, stretch=1)
        hboxOptions.addWidget(self.compare_button)
        self.options_panel.hide()
        self.options_button.toggled.connect(self.options_panel.setVisible)

        # Complex mode replaces the Options row: the Symbolic tab runs one chosen
        # engine, the Numerical tab one chosen method with a step size.
        self._mode = "simple"
        self.mode_tabs = QTabWidget(self)
        self.mode_tabs.setObjectName("complexModeTabs")
        wndSymbolic = QWidget(self.mode_tabs)
        vboxSymbolic = QVBoxLayout(wndSymbolic)
        self.engine_label = QLabel(wndSymbolic)
        vboxSymbolic.addWidget(self.engine_label)
        # One card per engine, saying what it is good at, so the choice is informed.
        # Engines without a runtime (Giac and FriCAS on Windows) stay, greyed out.
        gridEngines = QGridLayout()
        self.engine_group = QButtonGroup(self)
        self.engine_cards: dict[str, QPushButton] = {}
        for iEngine, szEngine in enumerate(SYMBOLIC_ENGINES):
            btnCard = QPushButton(wndSymbolic)
            btnCard.setObjectName("engineCard")
            btnCard.setCheckable(True)
            btnCard.setStyleSheet("text-align: left; padding: 5px 8px; font-size: 11px;")
            # Both columns fit the width there is.
            btnCard.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btnCard.setEnabled(engine_choice.engine_available(szEngine))
            self.engine_group.addButton(btnCard)
            gridEngines.addWidget(btnCard, iEngine // 2, iEngine % 2)
            self.engine_cards[szEngine] = btnCard
        self.engine_cards["sympy"].setChecked(True)
        vboxSymbolic.addLayout(gridEngines)
        # Every engine on the same integral, each answer checked the same way.
        self.compare_engines_button = QPushButton(wndSymbolic)
        self.compare_engines_button.setObjectName("compareEnginesButton")
        self.compare_engines_button.clicked.connect(self.compare_engines)
        hboxEngines = QHBoxLayout()
        hboxEngines.addStretch(1)
        hboxEngines.addWidget(self.compare_engines_button)
        vboxSymbolic.addLayout(hboxEngines)
        wndNumerical = QWidget(self.mode_tabs)
        vboxNumerical = QVBoxLayout(wndNumerical)
        hboxNumerical = QHBoxLayout()
        self.numerical_label = QLabel(wndNumerical)
        self.numerical_combo = QComboBox(wndNumerical)
        self.numerical_combo.addItems(NUMERICAL_METHODS)
        # A long method name must not make the column wider than the window gives it.
        self.numerical_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.numerical_combo.setMinimumContentsLength(8)
        self.step_label = QLabel(wndNumerical)
        self.step_edit = QLineEdit(wndNumerical)
        self.step_edit.setObjectName("stepSizeField")
        self.step_edit.setFixedWidth(
            self.step_edit.fontMetrics().horizontalAdvance("0.000001") + 24
        )
        self.step_edit.returnPressed.connect(self.calculate)
        self.complex_compare_button = QPushButton(wndNumerical)
        self.complex_compare_button.clicked.connect(self.compare_methods)
        for wndItem in (self.numerical_label, self.numerical_combo, self.step_label):
            hboxNumerical.addWidget(wndItem, stretch=1 if wndItem is self.numerical_combo else 0)
        hboxNumerical.addWidget(self.step_edit)
        self.step_note = QLabel(wndNumerical)
        # What the chosen method computes, how its error falls, and what Δx will do.
        self.step_preview = QLabel(wndNumerical)
        self.step_preview.setObjectName("stepPreview")
        self.method_formula = QLabel(wndNumerical)
        self.method_formula.setObjectName("methodFormula")
        self.method_formula.setWordWrap(True)
        self.method_error = QLabel(wndNumerical)
        self.method_error.setObjectName("methodError")
        self.method_error.setWordWrap(True)
        vboxNumerical.addLayout(hboxNumerical)
        vboxNumerical.addWidget(self.step_note)
        vboxNumerical.addWidget(self.step_preview)
        vboxNumerical.addWidget(self.method_formula)
        vboxNumerical.addWidget(self.method_error)
        vboxNumerical.addWidget(self.complex_compare_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.mode_tabs.addTab(wndSymbolic, "")
        self.mode_tabs.addTab(wndNumerical, "")
        self.mode_tabs.hide()
        self.numerical_combo.currentTextChanged.connect(self._update_step_field)
        self.step_edit.textChanged.connect(self._update_step_preview)
        for edtField in (self.lower, self.upper, self.function, self.parameters):
            if hasattr(edtField, "changed"):
                edtField.changed.connect(self._update_step_preview)
        if hasattr(self.parameters, "changed"):
            self.parameters.changed.connect(self.parameters_text_changed.emit)
            for edtField in (self.function, self.variable, self.lower, self.upper):
                edtField.changed.connect(lambda *_args: self._letters_timer.start())
        for szName, *_rest in FIELDS:
            edtField = getattr(self, szName)
            if hasattr(edtField, "changed"):
                edtField.changed.connect(lambda *_args: self._check_stale())
        self._update_step_field()

        # Shown only while a calculation runs.
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 0)
        self.cancel_button = QPushButton(self)
        self.cancel_button.clicked.connect(self._stop)
        self.busy_panel = QWidget(self)
        hboxBusy = QHBoxLayout(self.busy_panel)
        hboxBusy.setContentsMargins(0, 0, 0, 0)
        self.stage_label = QLabel()
        hboxBusy.addWidget(self.stage_label)
        hboxBusy.addWidget(self.progress_bar, stretch=1)
        hboxBusy.addWidget(self.cancel_button)
        self.busy_panel.hide()

        # Shown only when a definite integral has a value and its graph is drawn.
        self.animation_total: float | None = None
        self.animation_state = "idle"
        self.animation_button = QPushButton(self)
        self.animation_button.setObjectName("areaAnimationButton")
        self.animation_button.clicked.connect(self.animation_requested.emit)
        self.animation_button.hide()
        # The animation's speed, beside the button and shown with it.
        self.animation_speed = 1.0
        self.speed_label = QLabel(self)
        self.speed_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.speed_slider.setObjectName("animationSpeedSlider")
        self.speed_slider.setRange(0, len(SPEEDS) - 1)
        self.speed_slider.setPageStep(1)
        self.speed_slider.setValue(SPEEDS.index(1.0))
        self.speed_slider.setFixedWidth(110)
        self.speed_value = QLabel(format_speed(1.0), self)
        self.speed_value.setMinimumWidth(self.speed_value.fontMetrics().horizontalAdvance("0.25× "))
        self.speed_slider.valueChanged.connect(self._speed_moved)
        self.speed_panel = QWidget(self)
        hboxSpeed = QHBoxLayout(self.speed_panel)
        hboxSpeed.setContentsMargins(12, 0, 0, 0)
        hboxSpeed.addWidget(self.speed_label)
        hboxSpeed.addWidget(self.speed_slider)
        hboxSpeed.addWidget(self.speed_value)
        self.speed_panel.hide()
        # The window moves these beside the graph's own toolbar.
        self.animation_panel = QWidget(self)
        hboxAnimation = QHBoxLayout(self.animation_panel)
        hboxAnimation.setContentsMargins(0, 0, 0, 0)
        hboxAnimation.addWidget(self.animation_button)
        hboxAnimation.addWidget(self.speed_panel)

        hboxActions = QHBoxLayout()
        hboxActions.addStretch(1)
        for btnAction in (self.calculate_button, self.options_button, self.reset_button):
            hboxActions.addWidget(btnAction)
        hboxActions.addStretch(1)

        self.m_grpIntegral = QGroupBox(self)
        self.m_grpIntegral.setObjectName("grpIntegral")
        vboxInput = QVBoxLayout(self.m_grpIntegral)
        vboxInput.setContentsMargins(10, 9, 10, 6)
        vboxInput.setSpacing(0)
        vboxInput.addWidget(self.math_panel)
        # The window puts a row for each parameter here.
        self.parameter_place = QVBoxLayout()
        self.parameter_place.setContentsMargins(0, 4, 0, 4)
        vboxInput.addLayout(self.parameter_place)
        self.m_lblTip = QLabel(self.m_grpIntegral)
        self.m_lblTip.setWordWrap(True)
        vboxInput.addWidget(self.m_lblTip)

        vboxMain = QVBoxLayout(self)
        vboxMain.setContentsMargins(0, 0, 0, 0)
        vboxMain.addWidget(self.m_grpIntegral)
        vboxMain.addLayout(hboxActions)
        vboxMain.addWidget(self.animation_panel)
        vboxMain.addWidget(self.options_panel)
        vboxMain.addWidget(self.mode_tabs)
        vboxMain.addWidget(self.busy_panel)
        # Take only the height the content needs; the window puts the results
        # right below, and any spare height goes under them.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.set_language(self.text)

    def _fit_math_panel(self, content_height: int) -> None:
        self.math_panel.setFixedHeight(max(140, int(content_height) + 10))

    # The letter to integrate over. The engines work in x: see variable_names.

    def variable_name(self) -> str:
        """The letter after d, or x while the box holds nothing usable."""
        try:
            return variable_from(self.variable.get_text())
        except ValueError:
            return "x"

    def _inner(self, text: str) -> str:
        """Text from an input as the engines read it, and theirs as the user reads it."""
        names = [name for name in self._remembered_values if len(name) > 1]
        return swap_math(text, self.variable_name(), names)

    def numeric_parameters(self, text: str) -> dict[str, float]:
        """{"a": 2.0} for "a=2"; x can be a parameter when the integral is over another letter."""
        values = numeric_parameters(self._inner(text))
        return {self._inner(name): value for name, value in values.items()}

    # A parameter can occur in the function, either limit, or both.

    def follow_letters(self) -> None:
        """Give every new letter the value 1, or the one it had; drop those that are gone."""
        self._letters_timer.stop()
        names = parameter_names(self._inner(self.function.get_text()))
        if names is None:
            return  # Half-typed: keep the rows as they are.
        for field in (self.lower, self.upper):
            extra = parameter_names(self._inner(field.get_text()))
            if extra is None:
                return  # Keep the existing rows while a limit is incomplete.
            names.extend(name for name in extra if name not in names)
        names = [self._inner(name) for name in names]
        current = assignment_texts(self.parameters.get_text())
        self._remembered_values.update(current)
        if list(current) == names:
            return
        values = {name: self._remembered_values.get(name, "1") for name in names}
        self.set_parameter_text(", ".join(f"{name}={value}" for name, value in values.items()))

    # Whether the shown result still belongs to the inputs.

    def _current_inputs(self) -> tuple[str, ...]:
        fields = (self.function, self.lower, self.upper, self.parameters)
        return (self.variable_name(), *("".join(field.get_text().split()) for field in fields))

    def _mark_calculated(self) -> None:
        self._calculated_inputs = self._current_inputs()
        self._check_stale()

    def _check_stale(self) -> None:
        stale = (
            self._calculated_inputs is not None
            and self._calculated_inputs != self._current_inputs()
        )
        if stale != self._stale:
            self._stale = stale
            self.stale_changed.emit(stale)

    def _t(self, key: str, fallback: str) -> str:
        return str(self.text.get(key, fallback))

    # Inputs shared with the main window, examples and history.

    def get_function_text(self) -> str:
        return self.function.get_text()

    def set_function_text(self, value: object) -> None:
        self.function.set_text(value)

    def set_parameter_text(self, value: object) -> bool:
        self.parameters.set_text(value)
        self._remembered_values.update(assignment_texts(self.parameters.get_text()))
        self.parameters_text_changed.emit(self.parameters.get_text())
        self._check_stale()
        return True

    def set_variable_text(self, value: object) -> None:
        self.variable.set_text(value or "x")
        self._check_stale()

    def preview_request(self, params_text: str) -> tuple[str, float, float] | None:
        """The function with these parameter values and the float limits, for a graph preview.

        None for an antiderivative, an infinite limit or input that does not read.
        """
        from parser_utils import parse_input_to_solving

        lower, upper = self.lower.get_text().strip(), self.upper.get_text().strip()
        if not lower or not upper:
            return None
        try:
            context = calculation.read_context(
                self._inner(self.function.get_text()),
                self._inner(params_text),
                self._inner(lower),
                self._inner(upper),
            )
            low, high = (float(parse_input_to_solving(context[key])) for key in ("lower", "upper"))
        except Exception:
            return None
        if not (np.isfinite(low) and np.isfinite(high)):
            return None
        return context["resolved_func"], low, high

    def selected_method(self) -> str:
        return (
            AUTO_METHOD
            if self.method_combo.currentIndex() == 0
            else self.method_combo.currentText()
        )

    def set_method(self, method: object) -> None:
        iMethod = (
            (AUTO_METHOD, *NUMERICAL_METHODS).index(method) if method in NUMERICAL_METHODS else 0
        )
        self.method_combo.setCurrentIndex(iMethod)
        if iMethod:
            self.options_button.setChecked(True)
        # Examples fill the fields and then set the method; refresh complex mode's preview.
        self._update_step_preview()

    # Simple mode is Auto with the Options row; complex mode is the two tabs.

    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        self._mode = "complex" if mode == "complex" else "simple"
        bComplex = self._mode == "complex"
        self.mode_tabs.setVisible(bComplex)
        self.options_button.setVisible(not bComplex)
        self.options_panel.setVisible(not bComplex and self.options_button.isChecked())
        self._update_step_preview()

    def selected_engine(self) -> str:
        return next(e for e, btnCard in self.engine_cards.items() if btnCard.isChecked())

    def _complex_symbolic(self) -> bool:
        return self._mode == "complex" and self.mode_tabs.currentIndex() == 0

    def _chosen_method(self) -> tuple[str, str]:
        """The numerical method (or Auto) and the step size Δx, empty for the default."""
        if self._mode != "complex":
            return self.selected_method(), ""
        szMethod = self.numerical_combo.currentText()
        return szMethod, self.step_edit.text().strip() if szMethod in STEP_METHODS else ""

    def _update_step_field(self) -> None:
        szMethod = self.numerical_combo.currentText()
        bUsesStep = szMethod in STEP_METHODS
        self.step_edit.setEnabled(bUsesStep)
        self.step_note.setVisible(not bUsesStep)
        szFormula, szError = METHOD_INFO[szMethod]
        self.method_formula.setText(szFormula)
        self.method_error.setText(szError)
        self._update_step_preview()

    def _update_step_preview(self, *_args) -> None:
        if self._mode != "complex":
            return  # Hidden in simple mode; set_mode refreshes it on the way in.
        try:
            # The function decides where the engine splits the interval.
            context = self._read_inputs()
            szFunction = context["resolved_func"]
        except Exception:
            context = {}
            szFunction = ""
        szPreview = step_preview(
            self.numerical_combo.currentText(),
            context.get("lower", self.lower.get_text()),
            context.get("upper", self.upper.get_text()),
            self.step_edit.text(),
            szFunction,
        )
        self.step_preview.setText(szPreview)
        self.step_preview.setVisible(bool(szPreview))

    def insert_at_cursor(self, latex: str) -> None:
        self.math_panel.insert_latex(latex)

    def dispatch_editor_command(self, command: str) -> None:
        self.math_panel.dispatch_active_command(command)

    def clear_inputs(self) -> None:
        for name, *_rest in FIELDS:
            getattr(self, name).clear()
        self.variable.set_text("x")
        # Programmatic changes do not reach the fields' changed signal.
        self._update_step_preview()
        self._letters_timer.stop()
        self._remembered_values.clear()
        self.parameters_text_changed.emit("")
        self._calculated_inputs = None
        self._check_stale()

    def refill(self, record: dict[str, object]) -> None:
        typed = record.get("typed") or record  # As it was written, before x changed places.
        self.variable.set_text(record.get("variable") or "x")
        self.function.set_text(typed.get("func", ""))
        self.parameters.set_text(typed.get("params", ""))
        self.lower.set_text(typed.get("lower", record.get("lower", "")))
        self.upper.set_text(typed.get("upper", record.get("upper", "")))
        self._letters_timer.stop()
        self._remembered_values.update(assignment_texts(self.parameters.get_text()))
        self.parameters_text_changed.emit(self.parameters.get_text())
        self._mark_calculated()  # The record's own result is shown with it.
        if self._mode != "complex":
            self.set_method(record.get("method", AUTO_METHOD))
        elif record.get("method") in NUMERICAL_METHODS:
            self.mode_tabs.setCurrentIndex(1)
            self.numerical_combo.setCurrentText(str(record["method"]))
            self.step_edit.setText(str(record.get("delta", "")))
        else:
            self.mode_tabs.setCurrentIndex(0)
            btnCard = self.engine_cards.get(str(record.get("engine")))
            if btnCard is not None and btnCard.isEnabled():
                btnCard.setChecked(True)
        self._update_step_preview()

    def reset(self) -> None:
        self._cancel_fricas_check()
        self._number_timer.stop()
        self._awaiting_exact = None
        self.clear_inputs()
        self.set_method(AUTO_METHOD)
        self.options_button.setChecked(False)
        self.step_edit.clear()
        self._update_step_preview()
        self.plot_clear_requested.emit()

    # Calculation lifecycle.

    def _read_inputs(self) -> dict[str, str]:
        variable = variable_from(self.variable.get_text())  # Says so if it cannot be used.
        function, parameters = self.function.get_text(), self.parameters.get_text()
        context = calculation.read_context(
            self._inner(function),
            self._inner(parameters),
            self._inner(self.lower.get_text()),
            self._inner(self.upper.get_text()),
        )
        context["variable"] = variable
        context["typed"] = {
            "func": function,
            "params": parameters,
            "lower": self.lower.get_text(),
            "upper": self.upper.get_text(),
        }
        return context

    def _numerical_inputs(
        self, method: str, context: dict[str, str], delta_text: str = "", *, cancel=None
    ):
        if self._mode == "complex" and calculation.choose_path(AUTO_METHOD, context) == "improper":
            raise ValueError("Use the Symbolic tab for infinite limits.")
        return prepare_tab2_inputs(
            context["resolved_func"],
            method,
            context["lower"],
            context["upper"],
            delta_text,
            shown_func=context["shown_func"],
            input_func=context["input_func"],
            params_text=context["params_text"],
            options={"cancel": self.cancel_event if cancel is None else cancel},
        )

    # Area animation.

    def set_animation_available(self, available: bool) -> None:
        """Show the button when the graph is drawn and the result has a value."""
        bVisible = bool(available) and self.animation_total is not None
        self.animation_button.setVisible(bVisible)
        self.speed_panel.setVisible(bVisible)

    def set_animation_speed(self, speed: float) -> None:
        """Move the slider to the offered speed nearest to ``speed``."""
        nearest = min(range(len(SPEEDS)), key=lambda index: abs(SPEEDS[index] - float(speed)))
        self.speed_slider.setValue(nearest)

    def _speed_moved(self, index: int) -> None:
        self.animation_speed = SPEEDS[index]
        self.speed_value.setText(format_speed(self.animation_speed))
        self.animation_speed_changed.emit(self.animation_speed)

    def set_animation_state(self, state: str) -> None:
        self.animation_state = state
        self._update_animation_text()

    def _update_animation_text(self) -> None:
        mapKeys = {
            "playing": ("animation_stop", "■ Stop"),
            "finished": ("animation_replay", "↻ Replay"),
        }
        szKey, szDefault = mapKeys.get(self.animation_state, ("animation_show", "▶ Show Animation"))
        self.animation_button.setText(self._t(szKey, szDefault))

    def _set_animation_total(self, value: object) -> None:
        try:
            total = float(value)
        except (TypeError, ValueError):
            total = None
        self.animation_total = total if total is not None and np.isfinite(total) else None

    def calculate(self) -> None:
        if not self._can_start():
            return
        self.follow_letters()
        self.animation_total = None
        self.set_animation_available(False)
        if self.animation_state != "idle":
            self.animation_stop_requested.emit()
        try:
            recRequest = self._read_inputs()
            szDelta = ""
            if self._complex_symbolic():
                szEngine = self.selected_engine()
                szPath = calculation.choose_path(AUTO_METHOD, recRequest)

                def fnWork():
                    return engine_choice.engine_result(
                        szEngine,
                        szPath,
                        recRequest,
                        timeout=SYMBOLIC_TIMEOUT_SECONDS,
                        cancel=self.cancel_event,
                    )

            else:
                szMethod, szDelta = self._chosen_method()
                szPath = calculation.choose_path(szMethod, recRequest)
                if szPath == "numerical":
                    # Checks the inputs now, so a bad entry shows its error at once.
                    self._numerical_inputs(szMethod, recRequest, szDelta)

                def fnWork():
                    return self._work(szPath, szMethod, recRequest, szDelta)

        except Exception as exc:
            self._show_error("integration_error", "Error in integration: ", exc)
            return
        self._request_inputs = self._current_inputs()
        self._check_stale()
        # The FriCAS verification box belongs to Auto; complex mode asked one engine.
        self._start_fricas_check(szPath if self._mode == "simple" else "numerical", recRequest)
        self._expect_exact(szPath, recRequest)
        request_id = self.calc_id
        if self._mode == "simple" and szPath != "numerical":
            recRequest["_progress"] = lambda message: self.progress_changed.emit(
                request_id, message
            )
        self._begin_work()
        run_in_background(
            self.thread_pool,
            fnWork,
            on_result=lambda result: (
                self._freeze_end(),
                self._finish(szPath, result, recRequest, delta=szDelta),
            ),
            on_error=lambda exc: (
                self._freeze_end(),
                self._end_exact_search(),
                self._show_error("integration_error", "Error in integration: ", exc),
            ),
            on_finished=self._finish_work,
        )

    # Number first (simple mode, Auto, both limits).

    def _progress(self, request_id, message):
        if self.worker_running and request_id == self.calc_id:
            self.stage_label.setText(message)

    def _accept_inputs(self):
        self._calculated_inputs = self._request_inputs
        self._check_stale()

    def _expect_exact(self, path: str, context: dict[str, str]) -> None:
        self._awaiting_exact = self.calc_id
        self._provisional = None
        bNumberFirst = (
            self._mode == "simple"
            and path in ("exact", "improper")
            and bool(context.get("lower") and context.get("upper"))
        )
        self._number_request = (path, context) if bNumberFirst else None
        if bNumberFirst:
            self._number_timer.start()
        else:
            self._number_timer.stop()

    def _show_number_first(self) -> None:
        """The exact search is taking a while: integrate numerically meanwhile."""
        if (
            not self.worker_running
            or self._awaiting_exact != self.calc_id
            or self._number_request is None
        ):
            return
        calc_id = self.calc_id
        path, context = self._number_request
        cancel = self.cancel_event
        run_in_background(
            self.thread_pool,
            lambda: symbolic_methods.numerical_fallback(
                context["resolved_func"], context["lower"], context["upper"], cancel=cancel
            ),
            on_result=lambda number: self._deliver_number(calc_id, path, context, number),
            on_error=lambda _error: None,  # The exact search still reports its own result.
        )

    def _deliver_number(self, calc_id: int, path: str, context: dict[str, str], number) -> None:
        if self.cancel_event.is_set() or calc_id != self._awaiting_exact:
            return  # The final result is already shown.
        value, error = number
        result = calculation.number_result(context, path, value, error)
        record = calculation.build_record(path, result, context)
        record.update(calc_id=calc_id, exact_pending=True, elapsed=self.elapsed_seconds())
        record["variable"] = context.get("variable", "x")
        self._accept_inputs()
        self._provisional = record
        self.provisional_record.emit(record)
        request = calculation.plot_request(path, result, context)
        if request is not None:
            self.plot_requested.emit(*request)

    def _end_exact_search(self) -> None:
        """Stopped or failed: a number already shown stays, no longer marked as searching."""
        self._awaiting_exact = None
        self._number_timer.stop()
        if self._provisional is not None:
            record = {k: v for k, v in self._provisional.items() if k != "exact_pending"}
            self._provisional = None
            self.provisional_record.emit(record)

    def _work(self, path: str, method: str, context: dict[str, str], delta: str = ""):
        if path == "numerical":
            return calculation.run_numerical(
                method, context, cancel=self.cancel_event, delta_text=delta
            )
        # Auto: when no exact form is found in time, give the numerical value instead.
        return calculation.auto_result(
            path, context, timeout=SYMBOLIC_TIMEOUT_SECONDS, cancel=self.cancel_event
        )

    def compare_methods(self) -> None:
        if not self._can_start():
            return
        self.follow_letters()
        self._start_fricas_check("numerical", {})
        try:
            szDelta = self._chosen_method()[1] if self._mode == "complex" else ""
            context = self._read_inputs()
            cancel = threading.Event()
            recInput = self._numerical_inputs(AUTO_METHOD, context, szDelta, cancel=cancel)
        except Exception as exc:
            self._show_error("comparison_error", "Error in method comparison: ", exc)
            return
        self._begin_work(cancel)
        run_in_background(
            self.thread_pool,
            lambda: compare_numerical_methods(recInput),
            on_result=lambda rows: (
                self._freeze_end(),
                self._finish_comparison(rows, recInput, context),
            ),
            on_error=lambda exc: (
                self._freeze_end(),
                self._show_error("comparison_error", "Error in method comparison: ", exc),
            ),
            on_finished=self._finish_work,
        )

    def compare_engines(self) -> None:
        """Run every symbolic engine on the integral and show the answers side by side."""
        if not self._can_start():
            return
        self.follow_letters()
        self._start_fricas_check("numerical", {})
        try:
            recRequest = self._read_inputs()
            szPath = calculation.choose_path(AUTO_METHOD, recRequest)
        except Exception as exc:
            self._show_error("comparison_error", "Error in engine comparison: ", exc)
            return
        self._begin_work()
        cancel = self.cancel_event
        request_id = self.calc_id
        self.stage_label.setText("Comparing engines…")
        self._comparison = self._comparison_dialog()
        self._comparison.show()

        def finish(report):
            self._freeze_end()
            if cancel.is_set() or self._comparison is None:
                return
            dialog = self._comparison
            for row in report["rows"]:
                self._add_engine_row(request_id, row)
            for index, engine in enumerate(SYMBOLIC_ENGINES):
                if not any(row["engine"] == engine for row in report["rows"]):
                    dialog.table.setRowHidden(index, True)
            dialog.summary.setText(report["summary"])
            if any(row["verdict"].endswith("(analysis)") for row in report["rows"]):
                dialog.summary.setText("Shared analysis decided divergence. Engines skipped.")
            self._comparison = None

        def failed(exc):
            self._freeze_end()
            if self._comparison is not None:
                self._comparison.reject()
            self._show_error("comparison_error", "Error in engine comparison: ", exc)

        run_in_background(
            self.thread_pool,
            lambda: engine_choice.compare_engines(
                szPath,
                recRequest,
                cancel=cancel,
                on_row=lambda row: self.engine_row.emit(request_id, row),
            ),
            on_result=finish,
            on_error=failed,
            on_finished=self._finish_work,
        )

    def _add_engine_row(self, request_id, row):
        dialog = self._comparison
        if request_id != self.calc_id or dialog is None or self.cancel_event.is_set():
            return
        table = dialog.table
        index = SYMBOLIC_ENGINES.index(row["engine"])
        verdict = row["verdict"]
        check = self._t(f"engine_verdict_{verdict}", verdict)
        if verdict.endswith("(analysis)"):
            check = "Skipped · shared analysis"
        elif verdict == "verified" and row.get("result", "").endswith("+ C"):
            check = "Passed derivative check"
        values = (
            row["name"],
            row["result"],
            "" if row["time"] is None else f"{row['time']:.3f}s",
            check,
        )
        for column, value in enumerate(values):
            table.setItem(index, column, QTableWidgetItem(value))
        if row["result"] and table.currentRow() < 0:
            table.setCurrentCell(index, 1)
        elif table.currentRow() == index:
            dialog.refresh()

    def _comparison_dialog(self):
        from qt_result_workspace import FormulaPreview
        from result_presenter import _parse_expression

        from solving import latex

        dialog = QDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.setWindowTitle(self._t("engine_comparison_title", "Engine Comparison"))
        dialog.resize(880, 420)
        columns = self.text.get("engine_comparison_columns", ("Engine", "Result", "Time", "Check"))
        table = dialog.table = QTableWidget(len(SYMBOLIC_ENGINES), len(columns), dialog)
        table.setHorizontalHeaderLabels(columns)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setColumnWidth(0, 130)
        table.setColumnWidth(1, 315)
        table.horizontalHeader().setStretchLastSection(True)
        for index, engine in enumerate(SYMBOLIC_ENGINES):
            table.setItem(index, 0, QTableWidgetItem(ENGINE_NAMES[engine]))
            table.setItem(index, 1, QTableWidgetItem(""))
            table.setItem(index, 2, QTableWidgetItem(""))
            table.setItem(index, 3, QTableWidgetItem("Pending…"))
        layout = QVBoxLayout(dialog)
        layout.addWidget(table)
        preview = FormulaPreview(dialog)
        layout.addWidget(preview, 1)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        dialog.summary = QLabel("Checking engines…")
        dialog.summary.setObjectName("engineComparisonSummary")
        dialog.summary.setWordWrap(True)
        actions.addWidget(dialog.summary, 1)
        plain, math_copy = QPushButton("Copy text"), QPushButton("Copy LaTeX")
        actions.addWidget(plain)
        actions.addWidget(math_copy)

        def selected():
            item = table.item(table.currentRow(), 1)
            return item.text() if item else ""

        def refresh():
            text = selected()
            formula = ""
            if text:
                try:
                    formula = latex(_parse_expression(text.replace("^", "**")))
                    if text.endswith("+ C"):
                        formula += " + C"
                except Exception:
                    pass
            preview.display(formula)
            plain.setEnabled(bool(text))
            math_copy.setEnabled(bool(formula))

        dialog.refresh = refresh
        table.currentCellChanged.connect(refresh)
        plain.clicked.connect(lambda: QApplication.clipboard().setText(selected()))
        math_copy.clicked.connect(lambda: QApplication.clipboard().setText(preview.formula))
        refresh()
        self.m_setComparisons.add(dialog)

        def closed(*_):
            self.m_setComparisons.discard(dialog)
            if self._comparison is dialog:
                self._comparison = None
                self.cancel_event.set()

        dialog.finished.connect(closed)
        return dialog

    def _start_fricas_check(self, path: str, context: dict[str, str]) -> None:
        """Ask FriCAS for a definite value beside the calculation, never before it."""
        self.calc_id += 1
        self._cancel_fricas_check()
        self._fricas_pending = False
        # FriCAS runs beside the dispatcher's plan for definite and improper integrals.
        if not integral_dispatcher.runs_beside(path, context):
            return
        cancel = threading.Event()
        self._fricas_cancel = cancel
        self._fricas_pending = True
        calc_id = self.calc_id
        self.fricas_check_started.emit(calc_id)
        run_fricas_in_background(
            self.thread_pool,
            lambda: fricas_check.definite_answer(context, cancel),
            on_result=lambda answer: self._deliver_fricas(calc_id, answer),
            on_error=lambda error: self._deliver_fricas(
                calc_id, None if is_cancellation(error) else {"state": "no_form"}
            ),
        )

    def _deliver_fricas(self, calc_id: int, answer) -> None:
        if calc_id == self.calc_id and answer is not None and not self.cancel_event.is_set():
            self.fricas_answer_ready.emit(calc_id, answer)

    def _cancel_fricas_check(self) -> None:
        if self._fricas_cancel is not None:
            self._fricas_cancel.set()
            self._fricas_cancel = None

    def _can_start(self) -> bool:
        if not self.worker_running:
            return True
        show_information_dialog(
            self,
            self._t("info", "Info"),
            self._t("already_running", "A calculation is already running."),
        )
        return False

    def _begin_work(self, cancel=None) -> None:
        self.cancel_event = cancel if cancel is not None else threading.Event()
        self.stage_label.setText("Calculating…")
        self.worker_running = True
        self.start_time = time.perf_counter()
        self.end_time = None
        self.busy_panel.show()
        self.busy_changed.emit(True)

    def _finish_work(self) -> None:
        self.worker_running = False
        self.busy_panel.hide()
        self.busy_changed.emit(False)
        if self._restart_pending:
            self._restart_pending = False
            QTimer.singleShot(0, self.calculate)

    # The graph's drags and the parameter sliders hand values back here.

    def _stop(self) -> None:
        """Stop: cancel the calculation and any restart a drag or slider asked for."""
        self._restart_pending = False
        self.cancel_event.set()
        self._cancel_fricas_check()
        self._end_exact_search()
        if self._comparison is not None:
            self._comparison.reject()
            self._comparison = None

    def recalculate(self) -> None:
        """Calculate now; if a calculation runs, cancel it and start once it has stopped."""
        if not self.worker_running:
            self.calculate()
            return
        self._stop()
        self._restart_pending = True

    def apply_dragged_limits(self, lower: float, upper: float, span: float | None = None) -> None:
        """Write limits dragged on the graph into the fields, then recalculate.

        A limit that did not move keeps its text (pi/4 stays pi/4); a moved one
        snaps to a round value near it (see interactive_values.snap_text).
        """
        from interactive_values import snap_text

        if span is None or not span > 0:
            span = abs(upper - lower) * (1 + 2 * 0.1) or 1.0
        fields = {"lower": (self.lower, lower), "upper": (self.upper, upper)}
        texts = {}
        for role, (field, value) in fields.items():
            try:
                resolved = calculation.resolve_limit(
                    self._inner(field.get_text()), self._inner(self.parameters.get_text())
                )
            except ValueError:
                continue
            if _same_value(resolved, value):
                texts[role] = field.get_text()
        for role, (_field, value) in fields.items():
            if role in texts:
                continue
            other = "upper" if role == "lower" else "lower"
            other_value = fields[other][1]
            texts[role] = snap_text(
                value, span, mirror=-other_value, mirror_text=_negated(texts.get(other))
            )
        self.lower.set_text(texts["lower"])
        self.upper.set_text(texts["upper"])
        self.recalculate()

    def method_text(self) -> str:
        if self._mode == "complex":
            if self._complex_symbolic():
                return ENGINE_NAMES[self.selected_engine()]
            return self.numerical_combo.currentText()
        return self.method_combo.currentText()

    def _freeze_end(self) -> None:
        # Fixed once the result arrives, so recording, plotting and the status
        # bar all report the same duration.
        self.end_time = time.perf_counter()

    def elapsed_seconds(self) -> float | None:
        if self.start_time is None:
            return None
        end = self.end_time if self.end_time is not None else time.perf_counter()
        return end - self.start_time

    def _show_error(self, key: str, fallback: str, error) -> None:
        if is_cancellation(error):
            return  # The user stopped the calculation; there is nothing to report.
        message = friendly_error_message(
            error,
            self.function.get_text(),
            self.lower.get_text(),
            self.upper.get_text(),
            table=self.text.get("message_text"),
        )
        message = swap_prose(message, self.variable_name())
        show_error_dialog(self, self._t("error", "Error"), self._t(key, fallback) + message)

    def _record(self, record: dict[str, object], template: str) -> None:
        # The template keeps the translatable words marked, so the history row
        # can be shown again in another language (see history_label).
        record = {k: v for k, v in record.items() if k != "display_value"}
        self.history_record.emit(
            {
                **record,
                "display": history_label(template, self.text),
                "display_template": template,
                "elapsed": self.elapsed_seconds(),
            }
        )

    # Results. The main window renders them; this screen records and plots them.

    def _finish(self, path: str, result, context: dict[str, str], *, delta: str = "") -> None:
        if self.cancel_event.is_set():
            self._end_exact_search()
            return
        self._awaiting_exact = None
        self._number_timer.stop()
        self._provisional = None
        record = calculation.build_record(path, result, context)
        record["calc_id"] = self.calc_id
        variable = record["variable"] = context.get("variable", "x")
        record["typed"] = context.get("typed")
        if self._fricas_pending:
            record["fricas_pending"] = True
        if delta:
            record["delta"] = delta
        if self._mode == "complex":
            record["mode"] = "complex"
        value = str(record["display_value"])
        if value == calculation.DIVERGENT:
            value = history_word("divergent", "Divergent")
        value = swap_math(value, variable)
        shown = swap_math(record["shown_func"], variable)
        d = f"d{variable}"
        # Complex mode: the engine that was asked, and why it gave nothing if it did not.
        szEngine = record.get("engine")
        szTag = f" [{ENGINE_NAMES.get(szEngine, szEngine)}]" if szEngine else ""
        if failure := record.get("engine_failure"):
            szWhy = self._t(f"engine_{failure}", failure)
            szWhy = szWhy.replace("{engine}", ENGINE_NAMES.get(szEngine, str(szEngine)))
        if record["type"] == "numerical":
            szStep = f", Δx = {delta}" if delta else ""
            template = (
                f"{history_word('history_numerical', 'Numerical')} ({record['method']}{szStep}): "
                f"∫[{record['lower']}, {record['upper']}] {shown} {d} {value}"
            )
        elif record["type"] == "indefinite":
            szAnswer = f"— {szWhy}" if failure else f"= {value}"
            template = f"{history_word('history_indefinite', 'Indefinite')}{szTag}: ∫ {shown} {d} {szAnswer}"
        else:
            word = (
                history_word("history_definite", "Definite")
                if record["type"] == "definite"
                else history_word("history_improper", "Improper")
            )
            szAnswer = f"— {szWhy}" if failure else _equals(value)
            template = (
                f"{word}{szTag}: ∫[{record['lower']}, {record['upper']}] {shown} {d} {szAnswer}"
            )
        if record.get("raw_type") == "recognized":
            template += f"  [{record['raw']}] " + history_word(
                "recognized_note", str(self.text["recognized_note"])
            )
        elif (source := record.get("exact_source")) in ("giac", "fricas", "rules"):
            note_key = f"{source}_note"
            template += "  " + history_word(note_key, str(self.text[note_key]))
        if pv := record.get("principal_value"):
            template += f"  ({history_word('principal_value_history', 'principal value')} "
            template += f"{_pv_display(pv)})"
        if record.get("engine_check") == "failed" and not failure:
            template += "  " + history_word(
                "engine_check_failed_history", "(did not pass the numerical check)"
            )
        self._accept_inputs()
        self._record(record, template)
        if record["type"] == "numerical":
            self._set_animation_total(record["raw"])
        elif record["type"] == "definite":
            self._set_animation_total(record["numeric_value"])
        # An improper graph shows the part of the curve near the finite limit (or 0);
        # the area animation needs a finite end, so animation_total stays None.
        request = calculation.plot_request(path, result, context)
        if request is None:
            self.plot_clear_requested.emit()
        else:
            self.plot_requested.emit(*request)
            if record["type"] == "numerical" and self._mode == "complex":
                shapes = rule_shapes(
                    str(record["resolved_func"]), str(record["method"]), record["segments"]
                )
                if shapes is not None:
                    self.rule_shapes_requested.emit(shapes)

    def _finish_comparison(self, rows: list[dict], inputs, context) -> None:
        if self.cancel_event.is_set():
            return
        aPassed = [row for row in rows if row["status"] == "ok"]
        if aPassed:
            variable = context["variable"]
            shown = swap_math(inputs.shown_func, variable)
            recBest = min(aPassed, key=lambda row: row["time"])
            szTemplate = (
                f"{history_word('history_comparison', 'Comparison')}: ∫[{inputs.lower_text}, {inputs.upper_text}] "
                f"{shown} d{variable}; {history_word('fastest', 'fastest')}={recBest['method']}"
            )
            self._record(
                {
                    "type": "comparison",
                    "typed": context["typed"],
                    "variable": variable,
                    "func": inputs.input_func,
                    "params": inputs.params_text,
                    "shown_func": inputs.shown_func,
                    "resolved_func": inputs.func_str,
                    "raw": rows,
                    "lower": inputs.lower_text,
                    "upper": inputs.upper_text,
                },
                szTemplate,
            )
        self._show_comparison_dialog(rows)

    def _show_comparison_dialog(self, rows: list[dict]) -> None:
        dlgCompare = QDialog(self)
        dlgCompare.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlgCompare.setWindowTitle(self._t("comparison_title", "Numerical Method Comparison"))
        dlgCompare.resize(900, 390)
        aColumns = tuple(
            self.text.get(
                "comparison_columns",
                (
                    "Method",
                    "Result",
                    "Estimate / SE",
                    "Actual error",
                    "Median time",
                    "Evaluations",
                    "Status",
                ),
            )
        )
        # Complex mode: most accurate first, with the most accurate and fastest marked.
        aNotes = [""] * len(rows)
        if self._mode == "complex":
            aRanked = rank_comparison(rows)
            rows = [recRow for recRow, _note in aRanked]
            aNotes = [szNote for _row, szNote in aRanked]
            aColumns = (*aColumns, self._t("comparison_note", "Note"))
        tblMethods = QTableWidget(len(rows), len(aColumns), dlgCompare)
        tblMethods.setHorizontalHeaderLabels(aColumns)
        for iRow, recMethod in enumerate(rows):
            aValues = (
                recMethod["method"],
                "" if recMethod["result"] is None else f"{recMethod['result']:.10g}",
                "" if recMethod["error"] is None else f"{recMethod['error']:.3e}",
                "" if recMethod.get("actual_error") is None else f"{recMethod['actual_error']:.3e}",
                f"{recMethod['time']:.6f}s",
                recMethod.get("evaluations", 0),
                recMethod["status"],
            )
            if self._mode == "complex":
                aValues = (*aValues, aNotes[iRow])
            for iCol, strCell in enumerate(aValues):
                tblMethods.setItem(iRow, iCol, QTableWidgetItem(str(strCell)))
        QVBoxLayout(dlgCompare).addWidget(tblMethods)
        self.m_setComparisons.add(dlgCompare)
        refDialog = weakref.ref(dlgCompare)

        def discard_dialog(*_args) -> None:
            dlgCurrent = refDialog()
            if dlgCurrent is not None:
                self.m_setComparisons.discard(dlgCurrent)

        dlgCompare.destroyed.connect(discard_dialog)
        dlgCompare.show()

    def set_language(self, text: dict[str, object]) -> None:
        self.text = dict(text)
        self.m_grpIntegral.setTitle(self._t("integral", "Integral"))
        self.m_lblTip.setText(self._t("entry_tip", ""))
        self.calculate_button.setText(self._t("calculate", "Calculate"))
        self.reset_button.setText(self._t("reset", "Reset"))
        self.options_button.setText(self._t("more_options", "More options"))
        self.method_label.setText(self._t("method", "Method:"))
        self.method_combo.setItemText(0, self._t("method_auto", "Auto (exact when possible)"))
        self.compare_button.setText(self._t("compare_methods", "Compare Methods"))
        self.mode_tabs.setTabText(0, self._t("mode_symbolic", "Symbolic"))
        self.mode_tabs.setTabText(1, self._t("mode_numerical", "Numerical"))
        self.engine_label.setText(self._t("engine", "Engine:"))
        szUnavailable = self._t("engine_unavailable_tip", "Not available on this computer")
        for szEngine, btnCard in self.engine_cards.items():
            szStrength, szAbout = ENGINE_INFO[szEngine]
            szLine = szStrength if btnCard.isEnabled() else szUnavailable
            btnCard.setText(f"{ENGINE_NAMES[szEngine]}\n{szLine}")
            btnCard.setToolTip(szAbout if btnCard.isEnabled() else f"{szAbout} {szUnavailable}.")
        self.numerical_label.setText(self._t("method", "Method:"))
        self.step_label.setText(self._t("step_size", "Step size Δx:"))
        self.step_edit.setPlaceholderText(self._t("step_default", "default"))
        self.step_note.setText(self._t("step_not_used", "This method chooses its own steps"))
        self.complex_compare_button.setText(self._t("compare_methods", "Compare Methods"))
        self.compare_engines_button.setText(self._t("compare_engines", "Compare Engines"))
        self.compare_engines_button.setToolTip(
            self._t(
                "compare_engines_tip",
                "Run every engine on this integral and check each answer the same way",
            )
        )
        self.cancel_button.setText(self._t("cancel_calculation", "Cancel calculation"))
        self._update_animation_text()
        self.speed_label.setText(self._t("animation_speed", "Speed:"))
        self.speed_slider.setToolTip(
            self._t("animation_speed_tip", "Animation speed, from 0.2× to 10×")
        )
        fnSetLabel = getattr(self.math_panel, "set_field_label", None)
        if fnSetLabel is not None:
            for szName, _role, _slot, szKey, szDefault in FIELDS:
                fnSetLabel(szName, self._t(szKey, szDefault))


__all__ = ["AUTO_METHOD", "IntegralTab", "NUMERICAL_METHODS"]
