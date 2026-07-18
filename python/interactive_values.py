"""Values the graph hands back to the input fields: limits after a drag, slider values.

A dragged value is written as a round number when it is close to one (within
SNAP of the visible range): an integer, about a tenth of the range, a multiple
of π/4, or the other limit mirrored (−a). Otherwise it is written to 3
significant figures, or more when the range is narrow for its size.
(The design asked for 2 %; at that width most slider positions snapped.)
"""

from __future__ import annotations

import math
import re
from fractions import Fraction

# 0.5 % of the range: wide enough to land on 2 or pi/2 with the mouse, narrow
# enough that a slider step of 1 % (1.0 → 1.1) is not pulled back.
SNAP = 0.005
FIGURES = 3
# A written value is never coarser than this share of the range: on [100, 101]
# three figures would turn 100.5 into 100.
RESOLUTION = 1 / 200


def snap_text(
    value: float, span: float, mirror: float | None = None, mirror_text: str | None = None
) -> str:
    """The text for ``value``: the closest round number within SNAP·span, else 3 figures."""
    if not math.isfinite(value):
        return "oo" if value > 0 else ("-oo" if value < 0 else "0")
    tolerance = SNAP * abs(span)
    candidates = [(float(round(value)), str(int(round(value))))]
    if span and math.isfinite(span):
        places = -math.floor(math.log10(abs(span) / 5))
        tenth = round(value, places)
        candidates.append((tenth, _decimal(tenth, places)))
    quarter = round(value / (math.pi / 4))
    if quarter:
        candidates.append((quarter * math.pi / 4, _pi_text(Fraction(quarter, 4))))
    if mirror is not None and math.isfinite(mirror):
        candidates.append((mirror, mirror_text or plain_text(mirror, span)))
    distance, text = min((abs(value - target), text) for target, text in candidates)
    return text if distance <= tolerance else plain_text(value, span)


def _pi_text(multiple: Fraction) -> str:
    sign = "-" if multiple < 0 else ""
    p, q = abs(multiple.numerator), multiple.denominator
    head = "pi" if p == 1 else f"{p}*pi"
    return f"{sign}{head}" if q == 1 else f"{sign}{head}/{q}"


def _decimal(value: float, places: int) -> str:
    text = f"{round(value, places):.{max(places, 0)}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def plain_text(value: float, span: float | None = None) -> str:
    """3 significant figures, more when ``span`` is narrow for the value's size.

    No exponent for 0.001 ≤ |value| < 10000, or when the span asks for more figures.
    """
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    places = FIGURES - 1 - math.floor(math.log10(abs(value)))
    finer = places
    if span and math.isfinite(span):
        finer = max(places, math.ceil(-math.log10(abs(span) * RESOLUTION)))
    if finer == places and not 1e-3 <= abs(value) < 1e4:
        return f"{value:.{FIGURES - 1}e}"
    return _decimal(value, finer)


def numeric_parameters(params_text: str) -> dict[str, float]:
    """The parameters whose value is a real number (b=pi yes, c=a+1 no).

    Each assignment is read on its own, so one that names another parameter
    does not hide the numeric ones beside it.
    """
    from parameter_utils import RESERVED_NAMES
    from parser_utils import parse_input_to_solving

    values = {}
    for piece in re.split(r"[;,]", params_text or ""):
        match = _ASSIGNMENT.match(piece)
        if not match or match.group(2) in RESERVED_NAMES or match.group(2) in values:
            continue
        try:
            value = parse_input_to_solving(match.group(4))
            if value.free_symbols:
                continue
            number = complex(value.evalf(20))
        except Exception:
            continue
        if number.imag == 0 and math.isfinite(number.real):
            values[match.group(2)] = float(number.real)
    return values


_ASSIGNMENT = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*=\s*)(.*?)(\s*)$", re.DOTALL)


def replace_parameter(params_text: str, name: str, value_text: str) -> str:
    """``params_text`` with ``name``'s value replaced; the rest keeps its text and order."""
    pieces = re.split(r"([;,])", params_text)
    for index in range(0, len(pieces), 2):
        match = _ASSIGNMENT.match(pieces[index])
        if match and match.group(2) == name:
            lead, key, equals, _old, tail = match.groups()
            pieces[index] = f"{lead}{key}{equals}{value_text}{tail}"
            break
    return "".join(pieces)
