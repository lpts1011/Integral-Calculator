"""Copies the two programs into build/sources, where the app is built from.

    python packaging/collect.py

Nothing is ever written into the two project folders. Only files that Git knows are
copied, as they are now, and build/sources/SOURCES.json says which versions they are.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "build" / "sources"
PROJECTS = {
    "calculator": ROOT.parent / "Integral-Calculator",
    "canvas": ROOT.parent / "IntegralCanvas",
}
# Needed in the app, but not in Git: Python for the browser, which reads the lines.
EXTRA = {"canvas": ["web/pyodide"]}
UNNEEDED = {"tests"}


def git(folder: Path, *arguments: str) -> str:
    command = ["git", "-C", str(folder), *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def collect(name: str, project: Path) -> dict:
    target = SOURCES / name
    target.mkdir(parents=True)
    # First as committed: a checkout can hide files such as the licences. Then as now.
    archive = subprocess.run(
        ["git", "-C", str(project), "archive", "HEAD"], check=True, capture_output=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as packed:
        packed.extractall(target, filter="data")
    for line in git(project, "ls-files", "-z").split("\0"):
        source = project / line
        if not line or not source.is_file() or Path(line).parts[0] in UNNEEDED:
            continue
        (target / line).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / line)
    for folder in UNNEEDED:
        shutil.rmtree(target / folder, ignore_errors=True)
    for extra in EXTRA.get(name, []):
        shutil.copytree(project / extra, target / extra)
    return {
        "commit": git(project, "rev-parse", "--short", "HEAD").strip(),
        "changed": bool(git(project, "status", "--porcelain").strip()),
    }


def main() -> int:
    shutil.rmtree(SOURCES, ignore_errors=True)
    versions = {name: collect(name, project) for name, project in PROJECTS.items()}
    (SOURCES / "SOURCES.json").write_text(json.dumps(versions, indent=2) + "\n")
    # Canvas's browser part needs its engine as one file.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(SOURCES / "canvas"))
    import serve

    serve.pack_engine()
    # matplotlib and what belongs to it are never loaded by the page.
    needed = {name.removeprefix("pyodide/") for name in serve.offline_files()}
    for wheel in (SOURCES / "canvas" / "web" / "pyodide").glob("*.whl"):
        if wheel.name not in needed:
            wheel.unlink()
    print(json.dumps(versions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
