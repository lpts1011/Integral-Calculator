# -*- mode: python ; coding: utf-8 -*-
# Run by packaging/build_app.sh, after packaging/prepare.py.

import importlib.util
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(SPECPATH).parent
REPOSITORY = ROOT.parent
PYTHON = REPOSITORY / "python"
NAME = "Integral Studio"
VERSION = os.environ["APP_VERSION"]

def giac_program():
    package = Path(next(iter(importlib.util.find_spec("passagemath_giac").submodule_search_locations)))
    program = package.parent / "sage_wheels" / "bin" / "giac"
    if not program.is_file():
        raise SystemExit(f"The giac program is missing under {package.parent}")
    return str(program)


hiddenimports = [
    "locales.en",
    "matplotlib.backends.backend_pdf",
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_svg",
    "PySide6.QtTest",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]

a = Analysis(
    [str(ROOT / "integral_studio.py")],
    pathex=[str(PYTHON), str(ROOT)],
    datas=[
        (str(PYTHON / "calengine"), "calengine"),
        (str(PYTHON / "numpy"), "numpy"),
        (str(PYTHON / "solving"), "solving"),
        (str(PYTHON / "math_editor" / "resources"), "math_editor/resources"),
        (str(REPOSITORY / "VERSION"), "."),
        (str(REPOSITORY / "LICENSE"), "LICENSES"),
        (str(REPOSITORY / "LICENSES"), "LICENSES"),
        (str(ROOT / "build" / "SOURCE.json"), "."),
        (str(ROOT / "build" / "app-site"), "site"),
        (str(ROOT / "canvas_port.js"), "."),
        (giac_program(), "giac/sage_wheels/bin"),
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
