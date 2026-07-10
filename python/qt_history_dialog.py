"""The History window: earlier calculations, one click from the toolbar."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QLabel, QListWidget, QVBoxLayout, QWidget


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


__all__ = ["HistoryDialog"]
