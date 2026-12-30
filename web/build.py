"""Build the static site into a folder (stdlib only, Python 3.10+).

    python web/build.py --out web/dist [--pyodide-cache DIR] [--no-pyodide]

The folder can be served as is, for example by GitHub Pages.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import html
import importlib.util
import json
import marshal
import runpy
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from string import Template

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
PYTHON = ROOT / "python"
# What the browser has instead of the desktop's modules of the same names.
BROWSER = PYTHON / "browser"
RESOURCES = PYTHON / "math_editor" / "resources"

STATIC_FILES = (
    "app.js",
    "studio.js",
    "history-lock.js",
    "studio.css",
    "compute.js",
    "fricas.js",
    "giac.js",
    "plot-tools.js",
    "plot.js",
    "worker.js",
    "style.css",
    "sw.js",
    "manifest.webmanifest",
)
# Top-level python/*.py files that only the desktop needs.
EXCLUDED_MODULES = {
    "run_tests.py",
    "sitecustomize.py",
    "Integral_Calculator.py",
    "runtime_self_test.py",
    "license_files.py",
    "interactive_values.py",
}
ENGINE_PACKAGES = ("calengine", "locales", "solving")
MATH_EDITOR_FILES = ("__init__.py", "syntax.py")
# THEMES["Classic"] keys that are not colours (the font gets its own stack).
NON_COLOUR_KEYS = {"font"}
FONT_STACK = '"Courier New", Courier, monospace'
ZIP_TIME = (2020, 1, 1, 0, 0, 0)


def read_version() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def classic_theme() -> dict:
    """Read THEMES["Classic"] from theme_utils.py without importing it (it needs matplotlib)."""
    tree = ast.parse((PYTHON / "theme_utils.py").read_text(encoding="utf-8"))
    names: dict = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
            if target == "CLASSIC":
                names["CLASSIC"] = ast.literal_eval(node.value)
            elif target == "THEMES":
                themes = eval(compile(ast.Expression(node.value), "theme_utils", "eval"), names)
                return themes[names["CLASSIC"]]
    raise RuntimeError("THEMES not found in theme_utils.py")


def theme_css() -> str:
    theme = classic_theme()
    lines = [
        f"  --{key.replace('_', '-')}: {value};"
        for key, value in theme.items()
        if key not in NON_COLOUR_KEYS
    ]
    lines.append(f"  --font: {FONT_STACK};")
    return ":root {\n" + "\n".join(lines) + "\n}\n"


def engine_files() -> list[tuple[str, Path]]:
    modules = {path.name: path for path in PYTHON.glob("*.py")}
    modules |= {path.name: path for path in BROWSER.glob("*.py")}
    files = [
        (name, path)
        for name, path in sorted(modules.items())
        if not name.startswith("qt_") and name not in EXCLUDED_MODULES
    ]
    for package in ENGINE_PACKAGES:
        for path in sorted((PYTHON / package).rglob("*")):
            rel = path.relative_to(PYTHON)
            if not path.is_file() or "tests" in rel.parts or "__pycache__" in rel.parts:
                continue
            if path.suffix in (".pyc", ".pyo"):
                continue
            files.append((rel.as_posix(), path))
    for name in MATH_EDITOR_FILES:
        files.append((f"math_editor/{name}", PYTHON / "math_editor" / name))
    return files


def same_python(lock: dict) -> bool:
    """Whether this Python writes bytecode that the one in the browser reads."""
    return lock["python"].split(".")[:2] == [str(number) for number in sys.version_info[:2]]


def without_docstrings(tree: ast.Module) -> ast.Module:
    """The page never shows them, and they would have to be downloaded."""
    kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, kinds) and ast.get_docstring(node, clean=False) is not None:
            first = node.body.pop(0)
            if not node.body and not isinstance(node, ast.Module):
                node.body.append(ast.copy_location(ast.Pass(), first))
    return tree


def compiled(name: str, source: bytes) -> bytes:
    """The module as an unchecked, hash-based .pyc, the same for the same source."""
    tree = ast.parse(source)
    if b"__doc__" not in source:
        tree = without_docstrings(tree)
    code = compile(tree, f"/engine/{name}", "exec", dont_inherit=True, optimize=0)
    head = importlib.util.MAGIC_NUMBER + (1).to_bytes(4, "little")
    return head + importlib.util.source_hash(source) + marshal.dumps(code)


def write_engine_zip(target: Path, *, bytecode: bool) -> int:
    """Compiled, the engine starts in the browser without compiling 600 modules.

    Always in a process of its own: the bytes that marshal writes depend on what else
    is loaded, and the name of the offline copy depends on the bytes."""
    kind = "bytecode" if bytecode else "source"
    command = [sys.executable, "-B", "-S", __file__, "--engine-only", kind, "--out", str(target)]
    return int(subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout)


def pack_engine(target: Path, *, bytecode: bool) -> int:
    files = engine_files()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in files:
            data = path.read_bytes()
            if bytecode and name.endswith(".py"):
                name, data = name + "c", compiled(name, data)
            info = zipfile.ZipInfo(name, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return len(files)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url: str, target: Path, expected: str) -> None:
    if target.is_file() and sha256(target) == expected:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    print(f"downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    actual = sha256(partial)
    if actual != expected:
        partial.unlink()
        raise RuntimeError(f"checksum mismatch for {url}: {actual} != {expected}")
    partial.replace(target)


def copy_pyodide(out: Path, cache: Path, lock: dict) -> None:
    target = out / "pyodide"
    target.mkdir(parents=True, exist_ok=True)
    files = {**lock["core"], **lock["packages"]}
    version_cache = cache / lock["version"]
    for name, expected in files.items():
        cached = version_cache / name
        fetch(lock["source"] + name, cached, expected)
        shutil.copy2(cached, target / name)


def shell_hash(out: Path, shell: list[str]) -> str:
    """The first 8 hex digits of a SHA-256 over the shell files' paths and bytes, in order."""
    digest = hashlib.sha256()
    for rel in sorted(name for name in shell if name != "./"):
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256((out / rel).read_bytes()).digest())
    return digest.hexdigest()[:8]


def write_service_worker(out: Path, version: str, pyodide_version: str) -> None:
    """Fill in sw.js: the version, the shell's content hash, the files it caches,
    and the Pyodide version, which names the separate Pyodide cache.

    The shell cache is named after the version and the hash, so any change to a
    shell file changes sw.js and reaches returning visitors. The Pyodide files
    are not listed: the worker takes them from pyodide-lock.json. FriCAS has a cache of
    its own, named after its files.
    """
    shell = ["./"]
    for path in sorted(out.rglob("*")):
        rel = path.relative_to(out).as_posix()
        if path.is_file() and rel != "sw.js" and not rel.startswith(("pyodide/", "fricas/dist/")):
            shell.append(rel)
    fricas = [path.relative_to(out).as_posix() for path in (out / "fricas/dist").iterdir()]
    sw = out / "sw.js"
    text = sw.read_text(encoding="utf-8")
    text = (
        text.replace("__VERSION__", version)
        .replace("__SHELL_HASH__", shell_hash(out, shell))
        .replace("__SHELL__", json.dumps(shell, indent=2))
        .replace("__PYODIDE_VERSION__", pyodide_version)
        .replace("__FRICAS_HASH__", shell_hash(out, fricas))
    )
    sw.write_text(text, encoding="utf-8")


def build(out: Path, cache: Path, with_pyodide: bool, must_compile: bool = False) -> None:
    version = read_version()
    lock = json.loads((WEB / "pyodide.lock.json").read_text(encoding="utf-8"))
    bytecode = same_python(lock)
    if must_compile and not bytecode:
        raise SystemExit(f"--compiled needs Python {lock['python']}, this is {sys.version}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for name in STATIC_FILES:
        shutil.copy2(WEB / name, out / name)
    labels = runpy.run_path(str(PYTHON / "locales" / "en.py"))["UI"]
    page = Template((WEB / "index.html").read_text(encoding="utf-8"))
    (out / "index.html").write_text(
        page.substitute(
            {key: html.escape(text) for key, text in labels.items() if isinstance(text, str)}
        ),
        encoding="utf-8",
    )
    shutil.copytree(WEB / "canvas", out / "canvas")
    shutil.copytree(WEB / "icons", out / "icons")
    shutil.copytree(WEB / "giac", out / "giac")
    shutil.copytree(WEB / "fricas", out / "fricas", ignore=shutil.ignore_patterns("build"))
    shutil.copytree(ROOT / "LICENSES", out / "licenses")
    shutil.copy2(ROOT / "LICENSE", out / "licenses" / "GPL-3.0.txt")

    (out / "theme.css").write_text(theme_css(), encoding="utf-8")
    shutil.copy2(RESOURCES / "results.html", out / "results.html")
    shutil.copy2(RESOURCES / "mathlive.min.js", out / "mathlive.min.js")
    shutil.copy2(RESOURCES / "field-text.js", out / "field-text.js")
    shutil.copytree(RESOURCES / "fonts", out / "fonts")

    count = write_engine_zip(out / "engine.zip", bytecode=bytecode)
    (out / "version.json").write_text(
        json.dumps({"version": version, "pyodide": lock["version"]}) + "\n", encoding="utf-8"
    )
    write_service_worker(out, version, lock["version"])
    note = "" if bytecode else f", not compiled: that needs Python {lock['python']}"
    print(f"engine.zip: {count} files{note}")
    if with_pyodide:
        copy_pyodide(out, cache, lock)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument(
        "--pyodide-cache", type=Path, default=WEB / ".pyodide-cache", help="download cache"
    )
    parser.add_argument("--no-pyodide", action="store_true", help="skip the Pyodide files")
    parser.add_argument(
        "--compiled", action="store_true", help="stop if this Python cannot compile the engine"
    )
    parser.add_argument("--engine-only", choices=("bytecode", "source"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.engine_only:
        print(pack_engine(args.out, bytecode=args.engine_only == "bytecode"))
        return 0
    build(args.out.resolve(), args.pyodide_cache.resolve(), not args.no_pyodide, args.compiled)
    return 0


if __name__ == "__main__":
    sys.exit(main())
