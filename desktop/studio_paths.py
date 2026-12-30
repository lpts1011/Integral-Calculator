"""Where the engine and the site are: in this repository, or inside the finished app."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parent
FROZEN = bool(getattr(sys, "frozen", False))
INSIDE = Path(getattr(sys, "_MEIPASS", HERE))

# The modules of Integral Calculator, and the built website, whose Canvas page is shown.
CALCULATOR = INSIDE if FROZEN else REPOSITORY / "python"
SITE = INSIDE / "site" if FROZEN else HERE / "build" / "site"


def engine_command() -> list[str]:
    """Starts this program again as an engine for Canvas."""
    if FROZEN:
        return [sys.executable, "--engine-worker"]
    return [sys.executable, str(HERE / "integral_studio.py"), "--engine-worker"]
