"""Integral Calculator's window as Studio uses it: integrals can be exchanged
with Canvas."""

from __future__ import annotations

import json
from typing import Any

from parameter_utils import assignment_texts
from parser_utils import parse_input_to_solving
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSplitter
from qt_main_window import IntegralCalculatorWindow
from studio_plot import StudioPlot
from studio_steps import as_text
from variable_names import swap_math


class StudioCalculator(IntegralCalculatorWindow):
    # There is a draft to restore, or none any more.
    draft_changed = Signal()

    def __init__(self, **options):
        self._from_canvas: tuple[dict[str, Any] | None, tuple[str, ...]] = (None, ())
        self.draft: dict[str, str] | None = None
        # The fields as an example filled them: nothing of the user's own.
        self._example: tuple[str, ...] | None = None
        super().__init__(**{"plot_factory": StudioPlot, **options})
        self.panels = QSplitter(Qt.Orientation.Vertical)
        self.panels.addWidget(self.plot_widget)
        self.panels.addWidget(self.steps_view)
        self.right_panel.layout().addWidget(self.panels)
        self.panels.setSizes([540, 360])
        for key, splitter in (("columns", self.workspace), ("rows", self.panels)):
            splitter.setChildrenCollapsible(False)
            splitter.setHandleWidth(7)
            splitter.handle(1).setToolTip("Drag to resize")
            if self.settings is not None and (state := self.settings.value(key)):
                splitter.restoreState(state)
        self.graph_action = self.view_menu.addAction("Graph Only")
        self.graph_action.setShortcut("Ctrl+Shift+G")
        self.graph_action.setCheckable(True)
        self.graph_action.toggled.connect(self.graph_only)
        self.input_error = ""

    def graph_only(self, on):
        self.left_scroll.setVisible(not on)
        self.steps_view.setVisible(not on)

    def unfinished(self):
        tab = self.calculator
        return tab._current_inputs() != tab._calculated_inputs and any(
            getattr(tab, key).get_text() for key in ("function", "lower", "upper", "parameters")
        )

    def inputs(self):
        tab = self.calculator
        return {
            key: getattr(tab, key).get_text()
            for key in ("variable", "function", "parameters", "lower", "upper")
        } | tab.way()

    def load_inputs(self, fields):
        tab = self.calculator
        self.graph_action.setChecked(False)
        tab.clear_inputs()
        self.clear_plot()
        tab.set_variable_text(fields.get("variable") or "x")
        tab.set_function_text(fields.get("function") or "")
        tab.set_parameter_text(fields.get("parameters") or "")
        tab.lower.set_text(fields.get("lower") or "")
        tab.upper.set_text(fields.get("upper") or "")
        tab.set_method(fields.get("method"), fields.get("engine"), fields.get("delta"))
        self._show_record(None)

    def _keep(self) -> None:
        """Before other inputs take the place of these: Restore draft brings them back."""
        fields = self.inputs()
        if self.calculator._current_inputs() != self._example and any(
            fields[key].strip() for key in ("function", "lower", "upper", "parameters")
        ):
            self.draft = fields
            self.draft_changed.emit()

    def apply_example(self, example: dict[str, Any]) -> None:
        self._keep()
        super().apply_example(example)
        self._example = self.calculator._current_inputs()

    def restore_draft(self):
        if self.draft and not self.calculator.worker_running:
            previous, self.draft = self.draft, self.inputs() if self.unfinished() else None
            self.load_inputs(previous)
            self.calculator.function.focus()
            self.status_label.setText("Draft restored.")
            self.draft_changed.emit()

    def copies(self):
        record = self.last_record or {}
        model = self.result_workspace.model
        latex = model.get("exact", {}).get("latex")
        values = {}
        if latex:
            raw = swap_math(str(record.get("raw", "")), record.get("variable") or "x")
            if raw:
                values["Exact answer"] = raw + (
                    " + C" if record.get("type") == "indefinite" else ""
                )
            values["LaTeX"] = latex
        if (number := record.get("numeric_value")) is not None:
            values["Decimal"] = str(number)
        return values

    def reset_inputs(self) -> None:
        """Empties the fields and the result; Restore draft brings the fields back."""
        self._keep()
        if self.calculator.worker_running:
            # Its result would appear over the empty fields.
            self.calculator._stop()
        super().reset_inputs()

    # ---- the steps in a window of their own ----

    def copy_steps(self, done) -> None:
        """All steps of the method that is chosen under the graph, as text for ``done``."""
        heading = str((self.last_record or {}).get("display", ""))

        def ready(text: str | None) -> None:
            if data := json.loads(text or "null"):
                done(as_text(heading, data))

        # The page knows which method is chosen.
        self.steps_view.web_view.page().runJavaScript(
            "JSON.stringify(window.resultWorkspace.snapshot())", ready
        )

    def has_steps(self) -> bool:
        return self.result_workspace.model.get("steps_state") == "available"

    # ---- exchange with Canvas ----

    def chosen_integral(self) -> dict[str, Any] | None:
        """The integral in the fields, as Canvas's openIntegral takes it. None if there
        is none or it cannot be read."""
        tab = self.calculator
        self.input_error = ""
        if not tab.function.get_text().strip():
            self.input_error = "Enter a function before opening it in Canvas."
            tab.function.focus()
            return None
        lower, upper = tab.lower.get_text().strip(), tab.upper.get_text().strip()
        if bool(lower) != bool(upper):
            self.input_error = (
                "Enter the missing " + ("upper" if lower else "lower") + " limit or clear both."
            )
            (tab.upper if lower else tab.lower).focus()
            return None
        tab.follow_letters()
        try:
            context = tab._read_inputs()
            for key in ("lower", "upper"):
                if context[key]:
                    parse_input_to_solving(context[key])
        except Exception as error:
            self.input_error = str(error) or "Check the function and its limits."
            return None
        return {
            "function": tab.function.get_text(),
            # The same with the parameters filled in, if Canvas uses their names already.
            "resolvedLimits": [context["lower"], context["upper"]],
            "filled": tab._inner(context["resolved_func"]),
            "lower": tab.lower.get_text(),
            "upper": tab.upper.get_text(),
            "variable": context["variable"],
            "values": assignment_texts(tab.parameters.get_text()),
            **tab.way(),
        }

    def open_integral(self, request: dict[str, Any]) -> None:
        """Puts an integral from Canvas into the fields and calculates it."""
        tab = self.calculator
        self._keep()
        self.load_inputs(request)
        self._from_canvas = (request, tab._current_inputs())
        tab.calculate()

    def came_from_canvas(self) -> dict[str, Any] | None:
        """The request behind the fields, as long as nothing in them was changed."""
        request, inputs = self._from_canvas
        self.calculator.follow_letters()
        return request if inputs == self.calculator._current_inputs() else None
