"""One-off dev tool: draw the PNG icons from web/icons/icon.svg.

Run with the desktop venv (it needs PySide6):
    ~/.venvs/integral-calculator/bin/python web/make_icons.py
The drawing itself comes from the desktop project (python/scripts/make_icon.py).
The outputs in web/icons/ are committed; the site build only copies them.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ICONS = Path(__file__).resolve().parent / "icons"


def draw(svg: str, size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return image


def main() -> None:
    _app = QGuiApplication([])
    svg = (ICONS / "icon.svg").read_text(encoding="utf-8")
    for size in (192, 512):
        draw(svg, size).save(str(ICONS / f"icon-{size}.png"))
    # iOS cuts the corners itself and shows transparent ones as black.
    square = re.sub(r'(<rect [^>]*) rx="\d+"', r"\1", svg)
    draw(square, 180).save(str(ICONS / "icon-180.png"))


if __name__ == "__main__":
    main()
