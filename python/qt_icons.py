"""Toolbar icons drawn with QPainter, so no image files ship with the app.

Each icon is drawn on a 24 × 24 grid with a thin round-capped line, at twice
the size for sharp edges on high-density screens.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_SCALE = 2


def _path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    return path


def _dot(p: QPainter, x: float, y: float, radius: float = 1.0) -> None:
    p.save()
    p.setBrush(p.pen().color())
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(x, y), radius, radius)
    p.restore()


def _keyboard(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3, 6, 18, 12), 2.5, 2.5)
    for x in (7, 10, 13, 16):
        _dot(p, x, 10, 0.9)
    for x in (7, 17):
        _dot(p, x, 13.5, 0.9)
    p.drawLine(QPointF(10, 14), QPointF(14, 14))


def _steps(p: QPainter) -> None:
    for y in (6.5, 12, 17.5):
        _dot(p, 5, y, 1.3)
        p.drawLine(QPointF(9, y), QPointF(20, y))


def _history(p: QPainter) -> None:
    path = QPainterPath(QPointF(4.5, 12))
    path.arcTo(QRectF(4.5, 4.5, 15, 15), 180, -300)
    p.drawPath(path)
    p.drawPath(_path((2.5, 9.5), (4.5, 12), (7, 10)))
    p.drawPath(_path((12, 8), (12, 12), (15, 14)))


def _tools(p: QPainter) -> None:
    p.drawPath(_path((18, 5), (6, 5), (12, 12), (6, 19), (18, 19)))


def _examples(p: QPainter) -> None:
    path = QPainterPath(QPointF(9, 16))
    path.cubicTo(QPointF(9, 13.5), QPointF(6, 12.5), QPointF(6, 9))
    path.arcTo(QRectF(6, 3, 12, 12), 180, -180)
    path.cubicTo(QPointF(18, 12.5), QPointF(15, 13.5), QPointF(15, 16))
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(9.5, 19), QPointF(14.5, 19))
    p.drawLine(QPointF(10.5, 21.5), QPointF(13.5, 21.5))


def _help(p: QPainter) -> None:
    p.drawEllipse(QRectF(3, 3, 18, 18))
    path = QPainterPath(QPointF(9.5, 9.5))
    path.arcTo(QRectF(9.5, 7, 5, 5), 180, -230)
    path.lineTo(12, 13.8)
    p.drawPath(path)
    _dot(p, 12, 16.8, 1.1)


_DRAWINGS: dict[str, Callable[[QPainter], None]] = {
    "keyboard": _keyboard,
    "steps": _steps,
    "history": _history,
    "tools": _tools,
    "examples": _examples,
    "help": _help,
}
ICON_NAMES = tuple(_DRAWINGS)


@cache
def toolbar_icon(name: str, color: str) -> QIcon:
    """Return the named icon drawn in ``color``; unknown names raise KeyError."""
    draw = _DRAWINGS[name]
    pixmap = QPixmap(24 * _SCALE, 24 * _SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(_SCALE, _SCALE)
    pen = QPen(QColor(color), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    draw(painter)
    painter.end()
    pixmap.setDevicePixelRatio(_SCALE)
    return QIcon(pixmap)
