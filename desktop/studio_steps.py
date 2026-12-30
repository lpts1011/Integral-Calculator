"""The steps of a result in a window of their own, with typeset formulas."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from qt_result_workspace import ResultStepsView, ResultWorkspace


class StudioResults(ResultWorkspace):
    """Says when there is something new to show, for the window with the steps."""

    payload_changed = Signal(object)
    stale_changed = Signal(bool)

    def _render(self) -> None:
        super()._render()
        self.payload_changed.emit(self._payload())

    def set_stale(self, stale: bool) -> None:
        super().set_stale(stale)
        self.stale_changed.emit(stale)

    def _finish_steps(self, generation: int, steps: object) -> None:
        super()._finish_steps(generation, steps)
        if generation == self._generation:
            self.payload_changed.emit(self._payload())


def as_text(heading: str, data: dict[str, Any]) -> str:
    """The chosen method as text: explanations in words, formulas in LaTeX."""
    model, labels = data.get("model", {}), data.get("labels", {})
    methods = model.get("methods") or []
    method = methods[min(model.get("method_index") or 0, len(methods) - 1)] if methods else {}
    parts = [part for part in (heading, method.get("label")) if part]
    for number, step in enumerate(method.get("steps") or model.get("steps") or [], 1):
        lines = [
            f"{number}. {labels.get(step.get('key'), step.get('key', ''))}",
            step.get("latex") or labels.get(step.get("text_key")) or step.get("text"),
            step.get("why"),
            labels.get(step.get("detail_key")) or step.get("detail"),
        ]
        parts.append("\n".join(line for line in lines if line))
    return "\n\n".join(parts)


class StepsWindow(QDialog):
    def __init__(self, parent: QWidget, title: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.resize(900, 720)
        self.heading = ""
        self.view = ResultStepsView(self)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.told = QLabel()
        row.addWidget(self.told, 1)
        self.copy_button = QPushButton("Copy steps")
        self.copy_button.setToolTip("The explanations, and the formulas in LaTeX")
        self.copy_button.clicked.connect(self.copy)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for button in (self.copy_button, close):
            button.setAutoDefault(False)
            row.addWidget(button)
        column.addLayout(row)

    def set_payload(self, payload: dict[str, Any], heading: str) -> None:
        self.heading = heading
        self.told.clear()
        self.copy_button.setEnabled(payload["model"].get("steps_state") == "available")
        self.view.set_payload(payload)

    def set_stale(self, stale: bool) -> None:
        self.view._queue_script(f"window.resultWorkspace.setStale({json.dumps(stale)});")

    def copy(self) -> None:
        # The page knows which method is chosen.
        self.view.web_view.page().runJavaScript(
            "JSON.stringify(window.resultWorkspace.snapshot())", self._copy
        )

    def _copy(self, text: str | None) -> None:
        if data := json.loads(text or "null"):
            QGuiApplication.clipboard().setText(as_text(self.heading, data))
            self.told.setText("Steps copied.")
