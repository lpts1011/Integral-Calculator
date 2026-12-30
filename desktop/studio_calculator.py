"""Integral Calculator's window as Studio uses it: its history is kept in a file, and
integrals can be exchanged with Canvas."""

from __future__ import annotations

import contextlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from parameter_utils import assignment_texts
from parser_utils import parse_input_to_solving
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QSplitter
from variable_names import swap_math

from qt_main_window import IntegralCalculatorWindow
from studio_plot import StudioPlot
from studio_steps import StepsWindow, StudioResults

VERSION = 1
MOST_KEPT = 200
# They belong to the run that made them: a FriCAS check that nobody will finish.
_PASSING = ("calc_id", "fricas_pending")
# What makes two calculations the same one.
_ASKED = (
    "func", "variable", "params", "lower", "upper", "method", "engine", "delta", "mode"
)  # fmt: skip


def _asked(record: dict[str, Any]) -> tuple:
    return (record.get("type") == "comparison", *(record.get(key) or "" for key in _ASKED))


def _surplus(records: list[dict[str, Any]]) -> list[int]:
    """The rows to give up, the oldest first. Favorites stay, however many there are, and
    so does the newest calculation."""
    ordinary = [row for row, record in enumerate(records[:-1]) if not record.get("favorite")]
    return ordinary[: max(0, len(records) - MOST_KEPT)]


def _read(path: Path) -> list[dict[str, Any]]:
    with contextlib.suppress(OSError, ValueError):
        saved = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(saved, dict) and saved.get("version") == VERSION:
            records = [
                record
                for record in saved.get("records") or []
                if isinstance(record, dict)
                and all(isinstance(record.get(key), str) for key in ("display", "type", "func"))
            ]
            for row in reversed(_surplus(records)):
                del records[row]
            return records
    return []


class StudioCalculator(IntegralCalculatorWindow):
    storage_changed = Signal()
    # There is a draft to restore, or none any more.
    draft_changed = Signal()

    def __init__(self, *, history_path: Path | None = None, **options):
        """Without a path the history lasts as long as the window."""
        self.history_path = history_path
        self._from_canvas: tuple[dict[str, Any] | None, tuple[str, ...]] = (None, ())
        self.draft: dict[str, str] | None = None
        # The fields as an example filled them: nothing of the user's own.
        self._example: tuple[str, ...] | None = None
        self.steps_window: StepsWindow | None = None
        super().__init__(
            **{"plot_factory": StudioPlot, "result_workspace_factory": StudioResults, **options}
        )
        self.result_workspace.payload_changed.connect(self._show_in_steps_window)
        self.result_workspace.stale_changed.connect(self._steps_are_stale)
        # Beside History, not only in the menu.
        self.toolbar.insertAction(self.examples_action, self.steps_action)
        self.toolbar.widgetForAction(self.steps_action).setFocusPolicy(Qt.FocusPolicy.NoFocus)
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
        self.save_error = ""
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search calculations or dates")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._open_match)
        layout = self.history_dialog.layout()
        layout.insertWidget(1, self.search)
        row = QHBoxLayout()
        self.favorites = QCheckBox("Favorites only")
        self.favorites.toggled.connect(self._filter)
        row.addWidget(self.favorites)
        row.addStretch()
        for text, slot in (
            ("★ Favorite", self._star),
            ("Delete", self._delete),
            ("Clear history…", self.clear_history),
        ):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)
        for record in _read(history_path) if history_path else []:
            self.history.append(record)
            self.history_list.addItem(record["display"])
        self._filter()

    def graph_only(self, on):
        self.left_scroll.setVisible(not on)
        self.steps_view.setVisible(not on)

    def unfinished(self):
        tab = self.calculator
        return tab._current_inputs() != tab._calculated_inputs and any(
            getattr(tab, key).get_text() for key in ("function", "lower", "upper", "parameters")
        )

    def show_history(self):
        dialog = super().show_history()
        self.search.setFocus()
        self.search.selectAll()
        return dialog

    def _filter(self):
        query = self.search.text().casefold().strip()
        for index, record in enumerate(self.history):
            item = self.history_list.item(index)
            star = record.get("favorite", False)
            date = record.get("created", "")
            label = ("★ " if star else "") + (f"{date}  " if date else "") + record["display"]
            if item.text() != label:
                item.setText(label)
            item.setHidden(
                query not in label.casefold() or (self.favorites.isChecked() and not star)
            )

    def _open_match(self):
        for index in reversed(range(len(self.history))):
            if not self.history_list.item(index).isHidden():
                self.history_list.setCurrentRow(index)
                self.refill_history_row(index)
                self.history_dialog.hide()
                return

    def _selected(self):
        index = self.history_list.currentRow()
        if index >= 0 and not self.history_list.item(index).isHidden():
            return index
        return None

    def _star(self):
        if (index := self._selected()) is not None:
            record = self.history[index]
            record["favorite"] = not record.get("favorite")
            self._filter()
            self._save_history()

    def _delete(self):
        if (index := self._selected()) is not None and (
            QMessageBox.question(
                self.history_dialog,
                "Delete calculation",
                "Delete the selected calculation?",
                defaultButton=QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.history.pop(index)
            self.history_list.takeItem(index)
            self._save_history()

    def inputs(self):
        tab = self.calculator
        return {
            key: getattr(tab, key).get_text()
            for key in ("variable", "function", "parameters", "lower", "upper")
        }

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
        self._show_record(None)
        tab._update_step_preview()

    def _keep(self, *, calculated: bool = False) -> None:
        """Before other inputs take the place of these. What was calculated is in the
        history; only Reset keeps it here too."""
        fields = self.inputs()
        if not calculated and self.calculator._current_inputs() == self._example:
            return
        if self.unfinished() or (
            calculated
            and any(fields[key].strip() for key in ("function", "lower", "upper", "parameters"))
        ):
            self.draft = fields
            self.draft_changed.emit()

    def refill_history_row(self, row: int) -> dict[str, Any] | None:
        if 0 <= row < len(self.history):
            self._keep()
        return super().refill_history_row(row)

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

    # ---- history ----

    def add_history(self, record: dict[str, Any]) -> None:
        record["created"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        # The same calculation again takes the place of the earlier one, and stays a favorite.
        asked = _asked(record)
        for row in reversed(range(len(self.history))):
            if _asked(self.history[row]) == asked:
                if self.history.pop(row).get("favorite"):
                    record["favorite"] = True
                self.history_list.takeItem(row)
        super().add_history(record)
        for row in reversed(_surplus(self.history)):
            self.history.pop(row)
            self.history_list.takeItem(row)
        self._filter()
        self._save_history()

    def _note_fricas_check(self, record: dict[str, Any], check: dict[str, Any]) -> None:
        super()._note_fricas_check(record, check)
        self._filter()
        if check.get("state") != "checking":
            self._save_history()

    def reset_inputs(self) -> None:
        """Empties the fields and the result; earlier calculations stay, and Restore draft
        brings the fields back."""
        self._keep(calculated=True)
        if self.calculator.worker_running:
            # Its result would appear over the empty fields.
            self.calculator._stop()
        kept = list(self.history)
        super().reset_inputs()
        self.history.extend(kept)
        self.history_list.addItems([str(record.get("display", "")) for record in kept])

        self._filter()

    def clear_history(self) -> None:
        if (
            not self.history
            or QMessageBox.question(
                self.history_dialog,
                "Clear history",
                "Delete all calculations, including favorites?",
                defaultButton=QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        self.history.clear()
        self.history_list.clear()
        self._save_history()

    def _save_history(self) -> None:
        if self.history_path is None:
            return
        records = []
        for record in self.history:
            kept = {key: value for key, value in record.items() if key not in _PASSING}
            with contextlib.suppress(TypeError, ValueError):
                records.append(json.loads(json.dumps(kept)))
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            # Never half a file, whatever happens meanwhile.
            partial = self.history_path.with_suffix(".part")
            partial.write_text(
                json.dumps({"version": VERSION, "records": records}), encoding="utf-8"
            )
            os.replace(partial, self.history_path)
            self.save_error = ""
        except OSError:
            self.save_error = "History not saved. Check disk space and permissions."
            self.status_label.setText(self.save_error)
        self.storage_changed.emit()

    # ---- the steps in a window of their own ----

    def show_steps(self):
        """With typeset formulas; as text where there is only a summary."""
        if self.result_workspace.model.get("steps_state") not in ("available", "loading"):
            return super().show_steps()
        if self.steps_window is None:
            title = str(self.text.get("integration_steps", "Integration Steps"))
            self.steps_window = StepsWindow(self, title)
        self.steps_window.show()
        self._show_in_steps_window(self.result_workspace._payload())
        self.steps_window.raise_()
        self.steps_window.activateWindow()
        return self.steps_window

    def _show_in_steps_window(self, payload: dict[str, Any]) -> None:
        window = self.steps_window
        if window is not None and window.isVisible():
            record = self.last_record or {}
            window.set_payload(payload, str(record.get("display", "")))

    def _steps_are_stale(self, stale: bool) -> None:
        if self.steps_window is not None and self.steps_window.isVisible():
            self.steps_window.set_stale(stale)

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
