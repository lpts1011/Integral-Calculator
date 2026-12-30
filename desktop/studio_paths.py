"""Where the two programs are: beside this folder, or inside the finished app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))


def _folder(variable: str, inside: str, beside: Path) -> Path:
    if FROZEN:
        return Path(sys._MEIPASS) / inside
    return Path(os.environ.get(variable) or beside)


# The modules of Integral Calculator, and the project folder of IntegralCanvas.
CALCULATOR = _folder("STUDIO_CALCULATOR", ".", HERE.parent / "Integral-Calculator" / "python")
CANVAS = _folder("STUDIO_CANVAS", "canvas", HERE.parent / "IntegralCanvas")


def engine_command() -> list[str]:
    """Starts this program again as an engine for Canvas."""
    if FROZEN:
        return [sys.executable, "--engine-worker"]
    return [sys.executable, str(HERE / "integral_studio.py"), "--engine-worker"]
