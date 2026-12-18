"""Values the graph hands back to the input fields: limits after a drag, slider values.

A dragged value is written as a round number when it is close to one (within
SNAP of the visible range): an integer, a multiple of π/4, or the other limit
mirrored (−a). Otherwise it is written to 3 significant figures.
"""

from __future__ import annotations

import math
from fractions import Fraction

SNAP = 0.02
FIGURES = 3


def snap_text(
    value: float, span: float, mirror: float | None = None, mirror_text: str | None = None
) -> str:
    """The text for ``value``: the closest round number within SNAP·span, else 3 figures."""
    tolerance = SNAP * abs(span)
    candidates = [(float(round(value)), str(int(round(value))))]
    quarter = round(value / (math.pi / 4))
    if quarter:
        candidates.append((quarter * math.pi / 4, _pi_text(Fraction(quarter, 4))))
    if mirror is not None and math.isfinite(mirror):
        candidates.append((mirror, mirror_text or plain_text(mirror)))
    distance, text = min((abs(value - target), text) for target, text in candidates)
    return text if distance <= tolerance else plain_text(value)


def _pi_text(multiple: Fraction) -> str:
    sign = "-" if multiple < 0 else ""
    p, q = abs(multiple.numerator), multiple.denominator
    head = "pi" if p == 1 else f"{p}*pi"
    return f"{sign}{head}" if q == 1 else f"{sign}{head}/{q}"


def plain_text(value: float) -> str:
    """3 significant figures, without an exponent for 0.001 ≤ |value| < 10000."""
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    if not 1e-3 <= abs(value) < 1e4:
        return f"{value:.{FIGURES - 1}e}"
    digits = FIGURES - 1 - math.floor(math.log10(abs(value)))
    rounded = round(value, digits)
    text = f"{rounded:.{max(digits, 0)}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text
