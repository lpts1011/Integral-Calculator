# -*- mode: python ; coding: utf-8 -*-

import os
import sys

sys.path.insert(0, SPECPATH)
from license_files import license_datas

app_name = "Integral_Calculator_Python"
hiddenimports = [
    "locales.en",
    "matplotlib.backends.backend_qtagg",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]

excludes = [
    "_tkinter",
    "tkinter",
    "tests",
    "matplotlib.tests",
    "scipy._lib.tests",
    "scipy.cluster.tests",
    "scipy.constants.tests",
    "scipy.datasets",
    "scipy.fft.tests",
    "scipy.fftpack.tests",
    "scipy.integrate.tests",
    "scipy.interpolate.tests",
    "scipy.io.tests",
    "scipy.linalg.tests",
    "scipy.ndimage.tests",
    "scipy.optimize.tests",
    "scipy.signal.tests",
    "scipy.sparse.tests",
    "scipy.spatial.tests",
    "scipy.special.tests",
    "scipy.stats.tests",
    "solving.testing",
    "solving.testing.tests",
    "solving.integrals.tests",
    "solving.solvers.tests",
    "solving.utilities.tests",
    "IPython",
    "pytest",
]

a = Analysis(
    ["Integral_Calculator.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("calengine", "calengine"),
        ("solving", "solving"),
        ("math_editor/resources", "math_editor/resources"),
        (os.path.join(SPECPATH, "..", "VERSION"), "."),
        *license_datas(os.path.join(SPECPATH, "build", "licenses")),
    ],
    hiddenimports=hiddenimports,
    hookspath=["hooks"],
    hooksconfig={
        "matplotlib": {
            "backends": ["QtAgg"],
        },
    },
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# The UI uses Qt Widgets and WebEngine, with no QML imports.
def used_resource(entry):
    destination = entry[0].replace(chr(92), "/")
    return not destination.startswith(("PySide6/Qt/qml/", "PySide6/qml/"))

a.datas = [entry for entry in a.datas if used_resource(entry)]
a.binaries = [entry for entry in a.binaries if used_resource(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=app_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=app_name,
)
