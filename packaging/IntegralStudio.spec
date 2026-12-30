# -*- mode: python ; coding: utf-8 -*-
# Integral Calculator's macos_app.spec for the app with both programs. It is run by
# packaging/build_app.sh, on the copies in build/sources.

import ast
import importlib.util
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(SPECPATH).parent
CALCULATOR = ROOT / "build" / "sources" / "calculator"
CANVAS = ROOT / "build" / "sources" / "canvas"
PYTHON = CALCULATOR / "python"
NAME = "Integral Studio"
VERSION = os.environ["APP_VERSION"]

# Loaded from their files at run time, so PyInstaller does not see their imports.
LOADED = [
    CANVAS / "serve.py",
    CANVAS / "desktop_engine.py",
    *sorted((CANVAS / "python").glob("*.py")),
    CANVAS / "engine" / "web_api.py",
]


def imported(path):
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module


def giac_program():
    package = Path(next(iter(importlib.util.find_spec("passagemath_giac").submodule_search_locations)))
    program = package.parent / "sage_wheels" / "bin" / "giac"
    if not program.is_file():
        raise SystemExit(f"The giac program is missing under {package.parent}")
    return str(program)


own = {path.stem for path in LOADED} | {"serve"}
hiddenimports = sorted(
    {name for path in LOADED for name in imported(path) if name.split(".")[0] not in own}
    | {
        "locales.en",
        "matplotlib.backends.backend_pdf",
        "matplotlib.backends.backend_qtagg",
        "matplotlib.backends.backend_svg",
        "PySide6.QtTest",
        "PySide6.QtWebChannel",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
    }
)

a = Analysis(
    [str(ROOT / "integral_studio.py")],
    pathex=[str(PYTHON), str(ROOT)],
    datas=[
        (str(PYTHON / "calengine"), "calengine"),
        (str(PYTHON / "numpy"), "numpy"),
        (str(PYTHON / "solving"), "solving"),
        (str(PYTHON / "math_editor" / "resources"), "math_editor/resources"),
        (str(CALCULATOR / "VERSION"), "."),
        (str(CALCULATOR / "LICENSE"), "LICENSES"),
        (str(CALCULATOR / "LICENSES"), "LICENSES"),
        (str(CANVAS / "LICENSE"), "LICENSES/IntegralCanvas"),
        (str(CANVAS / "LICENSES"), "LICENSES/IntegralCanvas"),
        (str(ROOT / "build" / "sources" / "SOURCES.json"), "."),
        (giac_program(), "giac/sage_wheels/bin"),
        (str(CANVAS / "web"), "canvas/web"),
        *((str(path), str(Path("canvas") / path.parent.relative_to(CANVAS))) for path in LOADED),
    ],
    hiddenimports=hiddenimports,
    hooksconfig={"matplotlib": {"backends": ["QtAgg"]}},
    excludes=[
        "_tkinter",
        "tkinter",
        "tests",
        "matplotlib.tests",
        "scipy.datasets",
        "solving.testing",
        "IPython",
        "pytest",
        *(
            f"scipy.{part}.tests"
            for part in "_lib cluster constants fft fftpack integrate interpolate io linalg "
            "ndimage optimize signal sparse spatial special stats".split()
        ),
    ],
)

# The windows use Qt Widgets and WebEngine: no QML, no positioning, no on-screen
# keyboard, and no Qt framework that nothing here links to.
UNUSED_QT = (
    "PySide6/Qt/qml/",
    "PySide6/qml/",
    "PySide6/Qt/plugins/qmltooling/",
    "PySide6/Qt/plugins/position/",
    "PySide6/Qt/plugins/platforminputcontexts/",
)
FRAMEWORK = re.compile(r"PySide6/Qt/lib/(Qt\w+)\.framework/")


def linked_qt(path):
    listing = subprocess.run(["otool", "-L", path], capture_output=True, text=True).stdout
    return set(re.findall(r"@rpath/(Qt\w+)(?:\.framework|\s)", listing))


def needed_frameworks(binaries):
    inside, pending = {}, set()
    for destination, source, _kind in binaries:
        if match := FRAMEWORK.search(destination):
            inside.setdefault(match[1], []).append(source)
        elif destination.startswith("PySide6/"):
            pending |= linked_qt(source)
    needed = set()
    while pending:
        name = pending.pop()
        if name not in needed:
            needed.add(name)
            for source in inside.get(name, []):
                pending |= linked_qt(source) - needed
    return needed


def used(entry):
    if entry[0].startswith(UNUSED_QT):
        return False
    # A link to a framework names it only in its target, the second element.
    matches = [FRAMEWORK.search(str(path)) for path in entry[:2]]
    return all(match is None or match[1] in NEEDED for match in matches)


a.binaries = [entry for entry in a.binaries if not entry[0].startswith(UNUSED_QT)]
NEEDED = needed_frameworks(a.binaries)
a.datas = [entry for entry in a.datas if used(entry)]
a.binaries = [entry for entry in a.binaries if used(entry)]

exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=NAME, console=False, upx=False)
app = BUNDLE(
    COLLECT(exe, a.binaries, a.zipfiles, a.datas, name=NAME, upx=False),
    name=f"{NAME}.app",
    icon=str(ROOT / "icon" / "IntegralStudio.icns"),
    bundle_identifier="com.peichili.integralstudio",
    info_plist={
        "CFBundleName": NAME,
        "CFBundleDisplayName": NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
    },
)
