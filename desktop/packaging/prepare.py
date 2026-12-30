"""Builds what the app needs besides its modules: the site, and which source it is from.

    python packaging/prepare.py

The app shows only the site's Canvas page, with the engines of this computer. What the
page would need for graphs of its own, and FriCAS and Giac for the browser, stay out.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parent.parent
REPOSITORY = DESKTOP.parent
BUILD = DESKTOP / "build"
SITE = BUILD / "app-site"
# What the page can load in Pyodide when an engine does not start.
PACKAGES = ("numpy", "mpmath", "scipy")


def needed_wheels() -> set[str]:
    packages = json.loads((SITE / "pyodide" / "pyodide-lock.json").read_text())["packages"]
    needed: set[str] = set()
    waiting = list(PACKAGES)
    while waiting:
        package = packages[waiting.pop()]
        if package["file_name"] not in needed:
            needed.add(package["file_name"])
            waiting.extend(package["depends"])
    return needed


def git(*arguments: str) -> str:
    command = ["git", "-C", str(REPOSITORY), *arguments]
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""  # From an unpacked source archive.


def main() -> int:
    BUILD.mkdir(exist_ok=True)
    command = [sys.executable, str(REPOSITORY / "web" / "build.py"), "--out", str(SITE)]
    subprocess.run(command, check=True)
    needed = needed_wheels()
    for wheel in (SITE / "pyodide").glob("*.whl"):
        if wheel.name not in needed:
            wheel.unlink()
    for engine in ("fricas", "giac"):
        shutil.rmtree(SITE / engine)
    source = {"commit": git("rev-parse", "HEAD"), "changed": bool(git("status", "--porcelain"))}
    (BUILD / "SOURCE.json").write_text(json.dumps(source, indent=2) + "\n")
    print(json.dumps(source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
