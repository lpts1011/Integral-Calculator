"""Copy the calculation engine and the Pyodide files from Integral-Calculator-Web.

    python3 tools/copy_engine.py <Integral-Calculator-Web folder> [--commit HEAD] [--check]

The engine comes from a commit, never from the working tree, and is not changed
here. --check only lists the files that differ from that commit.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "engine"
PYODIDE = ROOT / "web" / "pyodide"
# Not needed by the page: drawing with matplotlib and test helpers.
SKIPPED = {
    "plot_utils.py",
    "requirements-ci.txt",
    "web_parity_cases.py",
}
SKIPPED_FOLDERS = {"tests", "resources"}


def git(repository: Path, *arguments: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repository), *arguments], check=True, capture_output=True
    ).stdout


def engine_files(repository: Path, commit: str) -> dict[str, bytes]:
    files = {}
    with tarfile.open(fileobj=io.BytesIO(git(repository, "archive", commit, "python"))) as archive:
        for member in archive.getmembers():
            path = Path(member.name).relative_to("python") if member.isfile() else None
            if path is None or path.name in SKIPPED or SKIPPED_FOLDERS & set(path.parts):
                continue
            files[path.as_posix()] = archive.extractfile(member).read()
    return files


def differences(files: dict[str, bytes]) -> list[str]:
    here = {
        path.relative_to(ENGINE).as_posix(): path.read_bytes()
        for path in ENGINE.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.name != "SOURCE"
    }
    return sorted(name for name in {*files, *here} if files.get(name) != here.get(name))


def copy_pyodide(repository: Path, commit: str) -> None:
    lock_text = git(repository, "show", f"{commit}:web/pyodide.lock.json")
    lock = json.loads(lock_text)
    cache = repository / "web" / ".pyodide-cache" / lock["version"]
    PYODIDE.mkdir(parents=True, exist_ok=True)
    for name, expected in {**lock["core"], **lock["packages"]}.items():
        data = (cache / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"{name} does not match its checksum.")
        (PYODIDE / name).write_bytes(data)
    (ROOT / "pyodide.lock.json").write_bytes(lock_text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repository", type=Path)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--check", action="store_true", help="only list the differences")
    options = parser.parse_args()
    commit = git(options.repository, "rev-parse", options.commit).decode().strip()
    files = engine_files(options.repository, commit)
    if options.check:
        changed = differences(files)
        print("\n".join(changed) or "The engine is the same.")
        return 1 if changed else 0
    if ENGINE.exists():
        shutil.rmtree(ENGINE)
    for name, data in files.items():
        target = ENGINE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (ENGINE / "SOURCE").write_text(f"Integral-Calculator-Web {commit}\n", encoding="utf-8")
    copy_pyodide(options.repository, commit)
    print(f"{len(files)} engine files from {commit[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
