"""The version shown in the About box.

The repository's VERSION file is the one source of the version. The desktop
apps carry a copy next to their other resources.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def app_version() -> str:
    """Return the version, or "" when the VERSION file cannot be found."""
    if getattr(sys, "frozen", False):
        root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        root = REPO_ROOT
    try:
        return (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
