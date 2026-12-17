"""Toolbar icons drawn with QPainter, so no image files ship with the app.

Each icon is drawn on a 24 × 24 grid in the classic look: filled shapes in the
icon's own colour with a darker outline of the same hue. They are drawn at
twice the size for sharp edges on high-density screens.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_SCALE = 2
_OUTLINE_WIDTH = 1.4
_WHITE = QColor("#ffffff")
_GREY = QColor("#808080")
_DARK_GREY = QColor("#000000")

ICON_COLOURS: dict[str, str] = {
    "keyboard": "#000080",
    "steps": "#008000",
    "history": "#800000",
    "tools": "#800080",
    "examples": "#ffff00",
    "help": "#000080",
    "mode": "#008080",
}


def _path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    return path


def _style(p: QPainter, fill: QColor, outline: QColor | None = None) -> None:
    """Fill closed shapes with ``fill`` and outline them (default: darker fill)."""
    clrEdge = outline if outline is not None else fill.darker(150)
    penBorder = QPen(clrEdge, _OUTLINE_WIDTH)
    penBorder.setCapStyle(Qt.PenCapStyle.SquareCap)
    penBorder.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(penBorder)
    p.setBrush(QBrush(fill))


def _stroke(p: QPainter, colour: QColor, width: float = _OUTLINE_WIDTH) -> None:
    penLine = QPen(colour, width)
    penLine.setCapStyle(Qt.PenCapStyle.SquareCap)
    penLine.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(penLine)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _keyboard(p: QPainter, colour: QColor) -> None:
    _style(p, QColor("#ffffff"), colour.darker(150))
    p.drawRect(QRectF(2.5, 5.5, 19, 13))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    for x in (5, 8.6, 12.2, 15.8):
        p.drawRect(QRectF(x, 8, 2.6, 2.4))
    p.drawRect(QRectF(5, 11.8, 2.6, 2.4))
    p.drawRect(QRectF(16.4, 11.8, 2.6, 2.4))
    p.drawRect(QRectF(8.6, 15, 6.8, 2))


def _steps(p: QPainter, colour: QColor) -> None:
    for y in (6.5, 12, 17.5):
        _stroke(p, _DARK_GREY, 1.6)
        p.drawLine(QPointF(9, y), QPointF(20, y))
        _style(p, colour)
        p.drawRect(QRectF(3.5, y - 1.5, 3, 3))


def _history(p: QPainter, colour: QColor) -> None:
    _style(p, colour)
    p.drawEllipse(QRectF(3, 3, 18, 18))
    _stroke(p, _WHITE, 1.8)
    p.drawPath(_path((12, 7), (12, 12), (15.5, 14.5)))


def _tools(p: QPainter, colour: QColor) -> None:
    _style(p, colour)
    p.drawRect(QRectF(3, 3, 18, 18))
    _stroke(p, _WHITE, 2)
    p.drawPath(_path((16.5, 7.5), (7.5, 7.5), (12, 12), (7.5, 16.5), (16.5, 16.5)))


def _examples(p: QPainter, colour: QColor) -> None:
    _style(p, _GREY)
    p.drawRoundedRect(QRectF(8.5, 17.5, 7, 3.5), 1, 1)
    _style(p, colour)
    path = QPainterPath(QPointF(9, 17))
    path.cubicTo(QPointF(9, 14), QPointF(5.5, 12.5), QPointF(5.5, 9))
    path.arcTo(QRectF(5.5, 2.5, 13, 13), 180, -180)
    path.cubicTo(QPointF(18.5, 12.5), QPointF(15, 14), QPointF(15, 17))
    path.closeSubpath()
    p.drawPath(path)


def _help(p: QPainter, colour: QColor) -> None:
    _style(p, colour)
    p.drawEllipse(QRectF(2.5, 2.5, 19, 19))
    _stroke(p, _WHITE, 2)
    path = QPainterPath(QPointF(9.3, 9.6))
    path.arcTo(QRectF(9.3, 6.6, 5.4, 5.4), 180, -230)
    path.lineTo(12, 13.8)
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_WHITE)
    p.drawEllipse(QPointF(12, 17), 1.2, 1.2)


def _mode(p: QPainter, colour: QColor) -> None:
    """Two tabbed pages: complex mode's Symbolic and Numerical tabs."""
    _style(p, _WHITE, _GREY)
    p.drawRect(QRectF(11.5, 3.5, 8, 4))
    _style(p, colour)
    back = _path((3.5, 20.5), (3.5, 3.5), (10.5, 3.5), (10.5, 7.5), (20.5, 7.5), (20.5, 20.5))
    back.closeSubpath()
    p.drawPath(back)
    _stroke(p, _WHITE, 1.6)
    for y in (12, 16):
        p.drawLine(QPointF(7, y), QPointF(17, y))


_DRAWINGS: dict[str, Callable[[QPainter, QColor], None]] = {
    "keyboard": _keyboard,
    "steps": _steps,
    "history": _history,
    "tools": _tools,
    "examples": _examples,
    "help": _help,
    "mode": _mode,
}
ICON_NAMES = tuple(_DRAWINGS)


@cache
def toolbar_icon(name: str) -> QIcon:
    """Return the named icon in its classic colour; unknown names raise KeyError."""
    fnDraw = _DRAWINGS[name]
    clrIcon = QColor(ICON_COLOURS[name])
    bmpIcon = QPixmap(24 * _SCALE, 24 * _SCALE)
    bmpIcon.fill(Qt.GlobalColor.transparent)
    dcIcon = QPainter(bmpIcon)
    dcIcon.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    dcIcon.scale(_SCALE, _SCALE)
    fnDraw(dcIcon, clrIcon)
    dcIcon.end()
    bmpIcon.setDevicePixelRatio(_SCALE)
    return QIcon(bmpIcon)
