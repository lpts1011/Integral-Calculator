"""The integral-steps panel under the graph and the History window."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from qt_async import run_in_background


StepsBuilder = Callable[[dict[str, Any] | None, Any], str]


class StepsPanel(QWidget):
    """Show the steps of the latest result; they are worked out off-thread."""

    def __init__(
        self,
        parent: QWidget | None,
        builder: StepsBuilder,
        *,
        thread_pool: QThreadPool | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("stepsPanel")
        self._builder = builder
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._record: dict[str, Any] | None = None
        self._text: dict[str, Any] = {}
        self._generation = 0

        self.title_label = QLabel(self)
        self.copy_button = QPushButton(self)
        self.copy_button.setObjectName("stepsCopyButton")
        self.view = QPlainTextEdit(self)
        self.view.setObjectName("stepsText")
        self.view.setReadOnly(True)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.copy_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header)
        layout.addWidget(self.view, stretch=1)

        self.copy_button.clicked.connect(self.copy)

    def content(self) -> str:
        return self.view.toPlainText()

    def set_text(self, text: dict[str, Any]) -> None:
        """Relabel the panel and rebuild the steps in the new language."""
        self._text = dict(text)
        self.title_label.setText(str(self._text.get("steps_title", "Integral Steps")))
        self.copy_button.setText(str(self._text.get("copy", "Copy")))
        self.refresh()

    def set_record(self, record: dict[str, Any] | None) -> None:
        self._record = record
        self.refresh()

    def refresh(self) -> None:
        self._generation += 1
        if self._record is None:
            self.view.setPlainText(
                str(self._text.get("steps_empty", "Calculate an integral, and its steps appear here."))
            )
            return
        self.view.setPlainText(str(self._text.get("steps_building", "Working out the steps...")))
        generation = self._generation
        record = self._record
        table = self._text.get("message_text")
        builder = self._builder

        def work() -> tuple[int, str]:
            try:
                return generation, str(builder(record, table))
            except Exception as error:  # Show the reason instead of a stuck panel.
                from error_utils import translate_message

                return generation, translate_message(str(error), table)

        # A bound method, so a result that arrives after the panel is gone is dropped.
        run_in_background(self._thread_pool, work, on_result=self._finish)

    def _finish(self, result: tuple[int, str]) -> None:
        generation, content = result
        if generation == self._generation:
            self.view.setPlainText(content)

    def copy(self) -> None:
        QApplication.clipboard().setText(self.content())


class HistoryDialog(QDialog):
    """A separate window that lists earlier calculations."""

    def __init__(self, parent: QWidget, history_list: QListWidget) -> None:
        super().__init__(parent)
        self.setObjectName("historyDialog")
        self.resize(620, 380)
        self.history_list = history_list
        self.tip_label = QLabel(self)
        self.tip_label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tip_label)
        layout.addWidget(history_list, stretch=1)

    def set_text(self, title: str, tip: str) -> None:
        self.setWindowTitle(title)
        self.tip_label.setText(tip)


__all__ = ["HistoryDialog", "StepsPanel"]
