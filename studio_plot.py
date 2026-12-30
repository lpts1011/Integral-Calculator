"""The graph of Integral as Studio shows it: zoom with the wheel or the trackpad, the value
of the function under the mouse, and files that can really be written."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from qt_plot import QtPlotWidget

KINDS = {
    "PNG picture (*.png)": ".png",
    "SVG drawing (*.svg)": ".svg",
    "PDF document (*.pdf)": ".pdf",
}
# A wheel notch, and one point that two fingers move on a trackpad.
NOTCH = 0.85
POINT = 0.995
# How far the view may go from the one the graph was drawn with.
CLOSEST, WIDEST = 1e-6, 1e3
SETTLED_MS = 300


class Readout(QWidget):
    """A dot on the curve and the numbers beside it, drawn over the graph.

    The graph itself is not drawn again for that, so the mouse stays quick."""

    def __init__(self, canvas: QWidget):
        super().__init__(canvas)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.text = ""
        self.place = QPointF()
        self.dot = False
        self.hide()

    def tell(self, text: str, place: QPointF, dot: bool) -> None:
        self.text, self.place, self.dot = text, place, dot
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.dot:
            painter.setPen(QColor("white"))
            painter.setBrush(QColor("#800000"))
            painter.drawEllipse(self.place, 4.5, 4.5)
        room = painter.fontMetrics().boundingRect(self.text)
        box = QRectF(0, 0, room.width() + 12, room.height() + 6)
        # Beside the point, and on the graph also near its right and upper edges.
        left = self.place.x() + 12
        if left + box.width() > self.width():
            left = self.place.x() - 12 - box.width()
        box.moveTo(max(0, left), max(0, self.place.y() - 12 - box.height()))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(QColor("#65645e"))
        painter.setBrush(QColor("#ffffe1"))
        painter.drawRect(box)
        painter.setPen(QColor("black"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.text)


class StudioPlot(QtPlotWidget):
    readout: Readout | None = None

    def __init__(self, parent: QWidget | None = None, theme: dict[str, str] | None = None):
        self._curve: tuple[str, object] | None = None
        super().__init__(parent, theme)
        self.readout = Readout(self.canvas)
        self.canvas.installEventFilter(self)
        self._settled = QTimer(self)
        self._settled.setSingleShot(True)
        self._settled.setInterval(SETTLED_MS)
        self._settled.timeout.connect(self.toolbar.push_current)
        # The toolbar's own dialog offers formats that the app has no writer for.
        self.toolbar.save_figure = self.save_figure
        action = self.toolbar._actions["save_figure"]
        action.triggered.disconnect()
        action.triggered.connect(lambda _checked=False: self.save_figure())

    # ---- zoom ----

    def plot_function(self, *arguments, **options) -> None:
        super().plot_function(*arguments, **options)
        # Home, Back and the bounds of the zoom belong to this graph, not to the one before.
        self._settled.stop()
        self.toolbar.update()
        left, right = self.axes.get_xlim()
        self._first_width = abs(right - left)

    def preview(self, function: str, lower: float, upper: float) -> None:
        """A slider or a limit is moving: from now on this is the function that is shown."""
        self._quiet()
        super().preview(function, lower, upper)
        if self._drawn_function is not None:
            self._last_plot = (str(function), lower, upper, None)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        factor = None
        if event.type() == QEvent.Type.Wheel:
            points, notches = event.pixelDelta().y(), event.angleDelta().y() / 120
            factor = POINT**points if points else NOTCH**notches
        elif (
            event.type() == QEvent.Type.NativeGesture
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            factor = 1 / max(0.2, 1 + event.value())
        if factor is None:
            return super().eventFilter(watched, event)
        if factor != 1:
            self.zoom(factor, event.position())
        return True

    def _pixels(self, place: QPointF) -> tuple[float, float]:
        """A place on the widget as the graph counts: device pixels, from the bottom."""
        ratio = self.canvas.device_pixel_ratio
        return place.x() * ratio, (self.canvas.height() - place.y()) * ratio

    def zoom(self, factor: float, place: QPointF) -> None:
        """Shows `factor` times as much, and what is under the mouse stays there."""
        spot = self._pixels(place)
        if not self._plotted or self._drag or self.animation_state == "playing":
            return
        if not self.axes.bbox.contains(*spot):
            return
        x, y = self.axes.transData.inverted().transform(spot)
        if self.toolbar._nav_stack() is None:
            self.toolbar.push_current()
        left, right = self.axes.get_xlim()
        share = abs(right - left) * factor / self._first_width
        if (share < CLOSEST and factor < 1) or (share > WIDEST and factor > 1):
            return
        bottom, top = self.axes.get_ylim()
        self.axes.set_xlim(x + (left - x) * factor, x + (right - x) * factor)
        self.axes.set_ylim(y + (bottom - y) * factor, y + (top - y) * factor)
        self._settled.start()
        self._quiet()
        self.canvas.draw_idle()

    # ---- the value under the mouse ----

    def value_at(self, x: float) -> float | None:
        """The drawn function's value, or None where it has no real one."""
        import calengine as np
        from numeric_methods import build_numeric_callable, numeric_values
        from parser_utils import evaluate_symbolic_function

        function = self._last_plot[0] if self._last_plot else None
        if function is None:
            return None
        try:
            if self._curve is None or self._curve[0] != function:
                self._curve = (
                    function,
                    build_numeric_callable(evaluate_symbolic_function(function)),
                )
            with np.errstate(all="ignore"):
                value = float(numeric_values(self._curve[1], np.array([x]))[0])
        except Exception:
            return None
        return value if math.isfinite(value) else None

    def _read(self, event) -> None:
        busy = self._drag or self.animation_state != "idle" or event.buttons
        if busy or not self._plotted or event.inaxes is not self.axes or event.xdata is None:
            self._quiet()
            return
        left, right = self.axes.get_xlim()
        # As many digits as one pixel is worth, and the value belongs to the x that is shown.
        spread = max(abs(event.xdata), 1e-300) / abs(right - left)
        digits = max(3, min(12, 3 + math.ceil(math.log10(spread))))
        x = float(f"{event.xdata:.{digits}g}")
        value = self.value_at(x)
        letter = (self.labels or {}).get("variable", "x")
        told = "undefined" if value is None else f"{value:.6g}"
        ratio = self.canvas.device_pixel_ratio
        across, up = event.x, event.y
        dot = False
        if value is not None:
            there = self.axes.transData.transform((x, value))
            if self.axes.bbox.contains(*there):
                (across, up), dot = there, True
        place = QPointF(across / ratio, self.canvas.height() - up / ratio)
        self.readout.tell(f"{letter} = {x:.{digits}g}   f({letter}) = {told}", place, dot)

    def _quiet(self) -> None:
        if self.readout is not None:
            self.readout.hide()

    def _mouse_moved(self, event) -> None:
        super()._mouse_moved(event)
        self._read(event)

    def _mouse_left(self, event) -> None:
        super()._mouse_left(event)
        self._quiet()

    def _mouse_pressed(self, event) -> None:
        self._quiet()
        super()._mouse_pressed(event)

    def _render_plot(self, *arguments, **options) -> None:
        self._quiet()
        super()._render_plot(*arguments, **options)

    def clear(self) -> None:
        self._quiet()
        super().clear()

    # ---- files ----

    def save_figure(self) -> str | None:
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        chosen, kind = QFileDialog.getSaveFileName(
            self, "Save Graph", str(Path(folder) / "Integral.png"), ";;".join(KINDS)
        )
        if not chosen:
            return None
        path = Path(chosen)
        if path.suffix.lower() not in KINDS.values():
            path = path.with_name(path.name + KINDS.get(kind, ".png"))
        try:
            self.figure.savefig(path, dpi=200)
        except (OSError, ImportError, ValueError) as error:
            QMessageBox.warning(self, "Save Graph", f"The graph was not saved: {error}")
            return None
        finally:
            self.canvas.draw_idle()
        return str(path)
