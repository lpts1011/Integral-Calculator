"""One-off dev tool: draw the classic app icon.

Run with the desktop venv (it needs PySide6):
    ~/.venvs/integral-calculator/bin/python web/make_icons.py
The outputs in web/icons/ are committed; the site build only copies them.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen

OUT = Path(__file__).resolve().parent / "icons"
BEIGE = "#ece9d8"
BLUE = "#316ac5"
SIZES = (180, 192, 512)


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    radius = size * 0.16
    bevel = max(1.0, size / 180)
    outer = QRectF(0, 0, size, size)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#808080"))
    p.drawRoundedRect(outer, radius, radius)
    p.setBrush(QColor(BEIGE))
    p.drawRoundedRect(outer.adjusted(bevel, bevel, -bevel, -bevel), radius, radius)
    # Light bevel on the top and left edges.
    pen = QPen(QColor("#ffffff"), bevel)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    inset = bevel * 1.5
    p.drawRoundedRect(QRectF(inset, inset, size - 2 * inset, size - 2 * inset), radius, radius)
    p.setPen(QColor("black"))
    font = QFont("Times New Roman")
    font.setStyleHint(QFont.StyleHint.Serif)
    font.setPixelSize(int(size * 0.78))
    p.setFont(font)
    p.drawText(QRectF(0, size * -0.02, size * 0.78, size), Qt.AlignmentFlag.AlignCenter, "∫")
    small = QFont("Times New Roman")
    small.setStyleHint(QFont.StyleHint.Serif)
    small.setItalic(True)
    small.setBold(True)
    small.setPixelSize(int(size * 0.22))
    p.setFont(small)
    p.setPen(QColor(BLUE))
    p.drawText(
        QRectF(size * 0.55, size * 0.62, size * 0.36, size * 0.26),
        Qt.AlignmentFlag.AlignCenter,
        "dx",
    )
    p.end()
    return image


def svg() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <rect width="512" height="512" rx="82" fill="#808080"/>
  <rect x="3" y="3" width="506" height="506" rx="82" fill="{BEIGE}"/>
  <rect x="7" y="7" width="498" height="498" rx="82" fill="none" stroke="#ffffff" stroke-width="3"/>
  <text x="200" y="400" font-family="'Times New Roman', Times, serif" font-size="400" text-anchor="middle" fill="#000000">∫</text>
  <text x="365" y="400" font-family="'Times New Roman', Times, serif" font-size="112" font-style="italic" font-weight="bold" text-anchor="middle" fill="{BLUE}">dx</text>
</svg>
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    _app = QGuiApplication([])
    for size in SIZES:
        draw(size).save(str(OUT / f"icon-{size}.png"))
    (OUT / "icon.svg").write_text(svg(), encoding="utf-8")


if __name__ == "__main__":
    main()
