"""Draw the Integral Calculator app icon and write .icns, PNG and SVG files.

Run from python/ after changing the design:

    QT_QPA_PLATFORM=offscreen python scripts/make_icon.py

The icon is an integral sign beside a curve with the area under it. The body,
the line width and the colours match the CircuitCanvas icon.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "icon"
NAME = "IntegralCalculator"

# Everything is drawn on a 1024 grid; the body is Apple's 824 px rounded square.
BODY = (100, 100, 824, 185)
TOP, BOTTOM = "#1e3a8a", "#0f172a"
LIGHT, AREA, CURVE = "#e2e8f0", "#22d3ee", "#fbbf24"
# Each path is a start point and cubic curves (two control points and an end).
SIGN = ((492, 292), [(478, 232, 400, 226, 380, 322), (356, 440, 356, 584, 332, 702),
                     (312, 798, 234, 792, 220, 732)])  # fmt: skip
HUMP = ((520, 560), [(576, 540, 578, 388, 656, 388), (728, 388, 726, 500, 804, 474)])
BASE = 724


def _path(start, curves) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(*start)
    for curve in curves:
        path.cubicTo(*curve)
    return path


def draw_icon(size: int = 1024, body: tuple[int, int, int, int] = BODY) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 1024, size / 1024)

    x, y, side, radius = body
    square = QRectF(x, y, side, side)
    gradient = QLinearGradient(square.topLeft(), square.bottomLeft())
    gradient.setColorAt(0.0, QColor(TOP))
    gradient.setColorAt(1.0, QColor(BOTTOM))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(square, radius, radius)

    area = _path(*HUMP)
    area.lineTo(HUMP[1][-1][-2], BASE)
    area.lineTo(HUMP[0][0], BASE)
    area.closeSubpath()
    fill = QColor(AREA)
    fill.setAlphaF(0.55)
    painter.fillPath(area, fill)

    def pen(colour: str, width: float) -> QPen:
        line = QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        line.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return line

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(pen(LIGHT, 30))
    painter.drawLine(520, BASE, 804, BASE)
    painter.setPen(pen(CURVE, 34))
    painter.drawPath(_path(*HUMP))
    painter.setPen(pen(LIGHT, 58))
    painter.drawPath(_path(*SIGN))
    painter.end()
    return image


def svg() -> str:
    """The same drawing for the web page, filling the square."""

    def d(start, curves) -> str:
        return f"M{start[0]} {start[1]}" + "".join("C" + " ".join(map(str, c)) for c in curves)

    (left, _), (*_, right, _) = HUMP[0], HUMP[1][-1]
    line = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    x, y, side, radius = BODY
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {side} {side}">
  <defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{TOP}"/><stop offset="1" stop-color="{BOTTOM}"/></linearGradient></defs>
  <rect x="{x}" y="{y}" width="{side}" height="{side}" rx="{radius}" fill="url(#g)"/>
  <path d="{d(*HUMP)}L{right} {BASE}L{left} {BASE}Z" fill="{AREA}" fill-opacity=".55"/>
  <path d="M{left} {BASE}L{right} {BASE}" stroke="{LIGHT}" stroke-width="30" {line}/>
  <path d="{d(*HUMP)}" stroke="{CURVE}" stroke-width="34" {line}/>
  <path d="{d(*SIGN)}" stroke="{LIGHT}" stroke-width="58" {line}/>
</svg>
"""


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("Could not encode PNG")
    return bytes(data.data())


def scaled(master: QImage, size: int) -> QImage:
    return master.scaled(
        size,
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def write_icns(path: Path, master: QImage) -> None:
    # PNG-backed ICNS element types and their pixel sizes.
    elements = (
        (b"icp4", 16),
        (b"icp5", 32),
        (b"ic11", 32),
        (b"ic12", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic13", 256),
        (b"ic09", 512),
        (b"ic14", 512),
        (b"ic10", 1024),
    )
    chunks = b""
    for kind, size in elements:
        data = png_bytes(scaled(master, size))
        chunks += kind + struct.pack(">I", len(data) + 8) + data
    path.write_bytes(b"icns" + struct.pack(">I", len(chunks) + 8) + chunks)


def main() -> None:
    QGuiApplication([])
    master = draw_icon(1024)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / f"{NAME}.png").write_bytes(png_bytes(master))
    (ASSETS / f"{NAME}.svg").write_text(svg(), encoding="utf-8")
    write_icns(ASSETS / f"{NAME}.icns", master)
    for path in sorted(ASSETS.iterdir()):
        print(f"{path.name}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
