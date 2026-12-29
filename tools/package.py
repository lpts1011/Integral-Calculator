"""Build a standalone ZIP using tracked sources and the verified local Pyodide files."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = json.loads((root / "package.json").read_text())["version"]
name = "IntegralCanvas-" + version.removesuffix(".0")
dist = root / "dist"
dist.mkdir(exist_ok=True)
archive = dist / (name + ".zip")
lock = json.loads((root / "pyodide.lock.json").read_text())
runtime = {**lock["core"], **lock["packages"]}
for file, expected in runtime.items():
    path = root / "web/pyodide" / file
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Unexpected Pyodide file: {file}")

tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
files = [f for f in tracked if f and not f.startswith((".", "tests/"))]
files.extend("web/pyodide/" + file for file in runtime)
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
    for file in sorted(files):
        package.write(root / file, f"{name}/{file}")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n")
print(archive, digest)
