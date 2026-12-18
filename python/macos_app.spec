# -*- mode: python ; coding: utf-8 -*-

import os
import sys

sys.path.insert(0, SPECPATH)
from license_files import license_datas

app_name = "Integral_Calculator_Python"
app_version = os.environ.get("APP_VERSION", "10.0").strip()
if not app_version:
    raise ValueError("APP_VERSION must not be empty")
def giac_datas():
    """The giac program from the passagemath-giac wheel.

    PyInstaller sees that it is a Mach-O program: it collects the libraries it
    loads into Frameworks/passagemath_giac/.dylibs and points the program's
    rpath at them, so only the program itself is listed here.
    """
    import importlib.util
    from pathlib import Path

    if os.environ.get("INTEGRAL_CALCULATOR_BUNDLE_GIAC", "1") == "0":
        return []
    spec = importlib.util.find_spec("passagemath_giac")
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit(
            "passagemath-giac is not installed: pip install --no-deps passagemath-giac==10.8.16"
        )
    package = Path(next(iter(spec.submodule_search_locations)))
    program = package.parent / "sage_wheels" / "bin" / "giac"
    if not program.is_file():
        raise SystemExit(f"The giac program is missing under {package.parent}")
    return [(str(program), "giac/sage_wheels/bin")]


hiddenimports = [
    "locales.en",
    "matplotlib.backends.backend_qtagg",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]

a = Analysis(
    ["Integral_Calculator.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("calengine", "calengine"),
        ("numpy", "numpy"),
        ("solving", "solving"),
        ("math_editor/resources", "math_editor/resources"),
        (os.path.join(SPECPATH, "..", "VERSION"), "."),
        *license_datas(os.path.join(SPECPATH, "build", "licenses")),
        *giac_datas(),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={
        "matplotlib": {
            "backends": ["QtAgg"],
        },
    },
    runtime_hooks=[],
    excludes=[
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
    ],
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

app = BUNDLE(
    coll,
    name=f"{app_name}.app",
    icon=None,
    bundle_identifier="com.peichili.integralcalculator",
    info_plist={
        "CFBundleName": "Integral Calculator",
        "CFBundleDisplayName": "Integral Calculator",
        "CFBundleShortVersionString": app_version,
        "CFBundleVersion": app_version,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
    },
)
