"""One row for each parameter, under the integral: a box for its value and a slider.

The box and the slider hold the same value. A typed value may be exact
(``value_typed``: pi, sqrt(2), 1/3). Dragging the slider asks for a live preview
(``value_changing``, at most about 30 a second); letting go, or a keyboard
step, commits the value (``value_committed``). The window writes both into the
calculator's parameter text and recalculates. Each slider's range starts at the
value ± 5 and can be typed in the two small boxes; a name kept across edits of
the function keeps its range.
"""

from __future__ import annotations

import math
import time

from interactive_values import plain_text
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QSlider, QWidget
from qt_plot import FOLLOW_INTERVAL_MS

STEPS = 1000
DEFAULT_REACH = 5.0


class _Row:
    def __init__(self, parent: ParameterSliders, name: str, value: float):
        self.name = name
        self.minimum = value - DEFAULT_REACH
        self.maximum = value + DEFAULT_REACH
        self.label = QLabel(f"{name} =", parent)
        self.label.setObjectName("parameterName")
        self.edit = QLineEdit(parent)
        self.edit.setFixedWidth(84)
        self.edit.setAccessibleName(name)
        self.text = ""
        self.slider = QSlider(Qt.Orientation.Horizontal, parent)
        self.slider.setRange(0, STEPS)
        self.slider.setPageStep(STEPS // 10)
        self.slider.setSingleStep(STEPS // 100)
        self.low = QLineEdit(parent)
        self.high = QLineEdit(parent)
        for edit in (self.low, self.high):
            edit.setObjectName("parameterRange")
            edit.setFixedWidth(46)
        self.low.setAlignment(Qt.AlignmentFlag.AlignRight)

    def value_at(self, position: int) -> float:
        return self.minimum + (self.maximum - self.minimum) * position / STEPS

    def show_text(self, text: str) -> None:
        self.text = text
        self.edit.setText(text)

    def place(self, value: float) -> None:
        """Move the slider to ``value`` without announcing it."""
        span = self.maximum - self.minimum
        position = round((value - self.minimum) / span * STEPS) if span else 0
        self.slider.blockSignals(True)
        self.slider.setValue(max(0, min(STEPS, position)))
        self.slider.blockSignals(False)
        self.low.setText(plain_text(self.minimum, span))
        self.high.setText(plain_text(self.maximum, span))

    def widgets(self):
        return (self.label, self.edit, self.low, self.slider, self.high)


class ParameterSliders(QWidget):
    value_changing = Signal(str, float)
    value_committed = Signal(str, float)
    value_typed = Signal(str, str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._rows: dict[str, _Row] = {}
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(6)
        self._layout.setVerticalSpacing(4)
        self._layout.setColumnStretch(3, 1)
        self._range_tip = "Slider range"
        self._pending: tuple[str, float] | None = None
        self._last_emit = -math.inf
        self._by_drag = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.flush)
        self.hide()

    # Rows.

    def set_text(self, text: dict[str, object]) -> None:
        self._range_tip = str(text.get("parameter_range_tip", self._range_tip))
        for row in self._rows.values():
            self._tip(row)

    def set_parameters(self, values: dict[str, float], texts: dict[str, str] | None = None) -> None:
        """One row per name, in order; a kept name keeps its range.

        ``texts`` holds the values as written, so that pi stays pi in its box.
        """
        for name in [name for name in self._rows if name not in values]:
            row = self._rows.pop(name)
            for widget in row.widgets():
                self._layout.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
        for name, value in values.items():
            row = self._rows.get(name)
            if row is None:
                row = self._rows[name] = self._new_row(name, value)
            row.minimum = min(row.minimum, value)
            row.maximum = max(row.maximum, value)
            row.place(value)
            row.show_text((texts or {}).get(name) or plain_text(value, row.maximum - row.minimum))
        self._rows = {name: self._rows[name] for name in values}
        for index, row in enumerate(self._rows.values()):
            for column, widget in enumerate(row.widgets()):
                self._layout.addWidget(widget, index, column)
        self.setVisible(bool(self._rows))

    def _new_row(self, name: str, value: float) -> _Row:
        row = _Row(self, name, value)
        self._tip(row)
        row.slider.valueChanged.connect(lambda position, row=row: self._moved(row, position))
        row.slider.sliderReleased.connect(lambda row=row: self._released(row))
        row.edit.editingFinished.connect(lambda row=row: self._typed(row))
        row.low.editingFinished.connect(lambda row=row: self._range_edited(row))
        row.high.editingFinished.connect(lambda row=row: self._range_edited(row))
        return row

    def _tip(self, row: _Row) -> None:
        row.low.setToolTip(self._range_tip)
        row.high.setToolTip(self._range_tip)

    # Queries, for the window and tests.

    def names(self) -> list[str]:
        return list(self._rows)

    def slider(self, name: str) -> QSlider:
        return self._rows[name].slider

    def value_edit(self, name: str) -> QLineEdit:
        return self._rows[name].edit

    def range_edits(self, name: str) -> tuple[QLineEdit, QLineEdit]:
        return self._rows[name].low, self._rows[name].high

    def range_of(self, name: str) -> tuple[float, float]:
        row = self._rows[name]
        return (row.minimum, row.maximum)

    def value_of(self, name: str) -> float:
        row = self._rows[name]
        return row.value_at(row.slider.value())

    def set_range(self, name: str, minimum: float, maximum: float) -> None:
        row = self._rows[name]
        if not (math.isfinite(minimum) and math.isfinite(maximum) and minimum < maximum):
            row.place(row.value_at(row.slider.value()))
            return
        value = row.value_at(row.slider.value())
        row.minimum, row.maximum = minimum, maximum
        row.place(min(max(value, minimum), maximum))

    # Moving.

    def _moved(self, row: _Row, position: int) -> None:
        value = row.value_at(position)
        row.show_text(plain_text(value, row.maximum - row.minimum))
        if row.slider.isSliderDown():
            self._queue(row.name, value)
        else:
            # A keyboard step or a click on the track: no drag to wait for.
            self._by_drag = False
            self.value_committed.emit(row.name, value)

    def _released(self, row: _Row) -> None:
        self._timer.stop()
        self._pending = None
        self._by_drag = True
        self.value_committed.emit(row.name, row.value_at(row.slider.value()))

    def committed_by_drag(self) -> bool:
        """True when the latest commit ended a drag (it may snap); False for a key step."""
        return self._by_drag

    def _typed(self, row: _Row) -> None:
        text = row.edit.text().strip()
        if not text:
            row.show_text(row.text)
        elif text != row.text:
            row.text = text
            self.value_typed.emit(row.name, text)

    def _range_edited(self, row: _Row) -> None:
        try:
            minimum, maximum = float(row.low.text()), float(row.high.text())
        except ValueError:
            minimum = maximum = math.nan
        self.set_range(row.name, minimum, maximum)

    def _queue(self, name: str, value: float) -> None:
        self._pending = (name, value)
        if self._timer.isActive():
            return
        waited_ms = (time.monotonic() - self._last_emit) * 1000
        if waited_ms >= FOLLOW_INTERVAL_MS:
            self.flush()
        else:
            self._timer.start(max(1, int(FOLLOW_INTERVAL_MS - waited_ms)))

    def flush(self) -> None:
        """Announce a waiting move now."""
        self._timer.stop()
        pending, self._pending = self._pending, None
        if pending is not None:
            self._last_emit = time.monotonic()
            self.value_changing.emit(*pending)


__all__ = ["ParameterSliders"]
