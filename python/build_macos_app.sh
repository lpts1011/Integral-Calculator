#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
APP_VERSION="${APP_VERSION:-10.5}"
MACOS_SIGNING_IDENTITY="${MACOS_SIGNING_IDENTITY:--}"
MACOS_ENTITLEMENTS="${MACOS_ENTITLEMENTS:-macos_distribution.entitlements}"

if [[ ! "$APP_VERSION" =~ ^[0-9]+\.[0-9]+$ ]]; then
    echo "APP_VERSION must be MAJOR.MINOR, for example 6.0: $APP_VERSION"
    exit 1
fi

if [[ "$MACOS_SIGNING_IDENTITY" != "-" ]]; then
    if [[ ! -f "$MACOS_ENTITLEMENTS" ]]; then
        echo "Missing macOS distribution entitlements: $MACOS_ENTITLEMENTS"
        exit 1
    fi
    if ! security find-identity -v -p codesigning | \
        grep -Fq "$MACOS_SIGNING_IDENTITY"; then
        echo "Code-signing identity is not installed: $MACOS_SIGNING_IDENTITY"
        exit 1
    fi
fi

export APP_VERSION

for asset in \
    math_editor/resources/editor.html \
    math_editor/resources/results.html \
    math_editor/resources/mathlive.min.js; do
    if [[ ! -f "$asset" ]]; then
        echo "Missing required live-editor asset: $asset"
        echo "Restore the offline assets with: ./scripts/vendor_mathlive.sh"
        exit 1
    fi
done

if [[ ! -d math_editor/resources/fonts ]] || \
    ! compgen -G "math_editor/resources/fonts/*.woff2" >/dev/null; then
    echo "Missing required MathLive fonts: math_editor/resources/fonts"
    echo "Restore the offline assets with: ./scripts/vendor_mathlive.sh"
    exit 1
fi

if ! "$PYTHON_BIN" -c 'import PySide6, PySide6.QtWebEngineWidgets' >/dev/null 2>&1; then
    echo "PySide6 with Qt WebEngine is not installed for: $PYTHON_BIN"
    echo "Activate the project environment or set PYTHON_BIN to its Python executable."
    exit 1
fi

if ! "$PYTHON_BIN" -m PyInstaller --version >/dev/null 2>&1; then
    echo "PyInstaller is not installed for: $PYTHON_BIN"
    echo "Install it with: $PYTHON_BIN -m pip install pyinstaller"
    exit 1
fi

EXISTING_WEBENGINE_VERSIONS="dist/Integral_Calculator_Python.app/Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework/Versions"
if [[ -d "$EXISTING_WEBENGINE_VERSIONS" ]]; then
    chmod u+w "$EXISTING_WEBENGINE_VERSIONS"
fi

"$PYTHON_BIN" -m PyInstaller --clean --noconfirm macos_app.spec

APP_PATH="dist/Integral_Calculator_Python.app"
WEBENGINE_FRAMEWORK="$APP_PATH/Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework"
WEBENGINE_VERSIONS="$WEBENGINE_FRAMEWORK/Versions"
EXTRA_WEBENGINE_VERSION="$WEBENGINE_FRAMEWORK/Versions/Resources"
CURRENT_WEBENGINE_VERSION="$WEBENGINE_FRAMEWORK/Versions/A"
# The signed app is installed at the top of the project folder, next to
# README.md. Set INTEGRAL_CALCULATOR_APP_PATH to install it somewhere else.
PROJECT_APP="$(cd .. && pwd)/Integral_Calculator_Python.app"
INSTALLED_APP="${INTEGRAL_CALCULATOR_APP_PATH:-$PROJECT_APP}"
LOCAL_APP_LINK="Integral_Calculator_Python.app"

# PySide6 6.11 wheels can contain an empty Versions/Resources directory.
# PyInstaller mistakes it for a framework version and duplicates WebEngine
# resources there, producing an invalid framework layout for code signing.
if [[ -d "$CURRENT_WEBENGINE_VERSION" ]] && \
    [[ -d "$EXTRA_WEBENGINE_VERSION" ]]; then
    if [[ -d "$EXTRA_WEBENGINE_VERSION/Resources" ]]; then
        ditto --norsrc \
            "$EXTRA_WEBENGINE_VERSION/Resources" \
            "$CURRENT_WEBENGINE_VERSION/Resources"
    fi
    if [[ -d "$EXTRA_WEBENGINE_VERSION/Helpers" ]]; then
        ditto --norsrc \
            "$EXTRA_WEBENGINE_VERSION/Helpers" \
            "$CURRENT_WEBENGINE_VERSION/Helpers"
    fi
    rm -rf "$EXTRA_WEBENGINE_VERSION"
fi

# Qt WebEngine can recreate the invalid empty Versions/Resources directory on
# first launch. Framework bundles are runtime resources, so keep this directory
# read-only after normalizing the version layout.
if [[ -d "$WEBENGINE_VERSIONS" ]]; then
    chmod 0555 "$WEBENGINE_VERSIONS"
fi

# FriCAS answers indefinite integrals and checks definite ones. Its runtime is
# copied in as plain files: PyInstaller would try to relink its ~1,400 compiled
# modules. Set INTEGRAL_CALCULATOR_BUNDLE_FRICAS=0 to build without FriCAS.
if [[ "${INTEGRAL_CALCULATOR_BUNDLE_FRICAS:-1}" != "0" ]]; then
    FRICAS_SOURCE="${INTEGRAL_CALCULATOR_FRICAS_RUNTIME:-build/fricas-wheel/runtime}"
    if ! compgen -G "$FRICAS_SOURCE/sage_wheels/lib/fricas/target/*/bin/FRICASsys" >/dev/null; then
        echo "Missing the FriCAS runtime: $FRICAS_SOURCE"
        echo "Install it with: $PYTHON_BIN -m pip install --no-deps --target build/fricas-wheel/runtime passagemath-fricas==10.8.16 passagemath-ecl==10.8.16"
        echo "or set INTEGRAL_CALCULATOR_BUNDLE_FRICAS=0 to build without FriCAS."
        exit 1
    fi
    FRICAS_APP_RUNTIME="$APP_PATH/Contents/Resources/fricas-runtime"
    rm -rf "$FRICAS_APP_RUNTIME"
    mkdir -p "$FRICAS_APP_RUNTIME"
    # Maxima, the FriCAS sources, its help and graphics files and the wheel
    # metadata are never used by the calculator.
    rsync -a \
        --exclude 'sage_wheels/lib/maxima' \
        --exclude 'sage_wheels/lib/fricas/target/*/src' \
        --exclude 'sage_wheels/lib/fricas/target/*/share/hypertex' \
        --exclude 'sage_wheels/lib/fricas/target/*/share/spadhelp' \
        --exclude 'sage_wheels/lib/fricas/target/*/share/texmf' \
        --exclude 'sage_wheels/lib/fricas/target/*/share/viewports' \
        --exclude 'sage/' \
        --exclude '*.dist-info' \
        "$FRICAS_SOURCE/" "$FRICAS_APP_RUNTIME/"
fi

if command -v dot_clean >/dev/null 2>&1; then
    dot_clean -m "$APP_PATH" 2>/dev/null || true
fi

find "$APP_PATH" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$APP_PATH" -type l -name __pycache__ -delete 2>/dev/null || true
find "$APP_PATH" -type f -name '*.pyc' -delete 2>/dev/null || true
find "$APP_PATH" \( -name '.DS_Store' -o -name '._*' \) -delete 2>/dev/null || true

if command -v xattr >/dev/null 2>&1; then
    xattr -cr "$APP_PATH" 2>/dev/null || true
    find "$APP_PATH" -type l -exec xattr -cs {} + 2>/dev/null || true
    for target in "$APP_PATH" "$APP_PATH/Contents/Frameworks/Python.framework" "$APP_PATH/Contents/Resources/Python.framework"; do
        xattr -d com.apple.FinderInfo "$target" 2>/dev/null || true
        xattr -d 'com.apple.fileprovider.fpfs#P' "$target" 2>/dev/null || true
    done
fi

if command -v codesign >/dev/null 2>&1; then
    SIGNING_DIR="$(mktemp -d "${TMPDIR:-/tmp}/integral-calculator-sign.XXXXXX")"
    cleanup_signing_dir() {
        if [[ -d "$SIGNING_DIR" ]]; then
            find "$SIGNING_DIR" -type d -exec chmod u+w {} + 2>/dev/null || true
            rm -rf "$SIGNING_DIR"
        fi
    }
    trap cleanup_signing_dir EXIT
    SIGNING_APP="$SIGNING_DIR/Integral_Calculator_Python.app"
    ditto --norsrc "$APP_PATH" "$SIGNING_APP"
    if command -v xattr >/dev/null 2>&1; then
        # Recent macOS adds a protected provenance attribute; clearing
        # attributes inside the read-only Versions directory needs write access.
        SIGNING_WEBENGINE_VERSIONS="$SIGNING_APP/Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework/Versions"
        if [[ -d "$SIGNING_WEBENGINE_VERSIONS" ]]; then
            chmod u+w "$SIGNING_WEBENGINE_VERSIONS"
        fi
        xattr -cr "$SIGNING_APP"
        if [[ -d "$SIGNING_WEBENGINE_VERSIONS" ]]; then
            chmod 0555 "$SIGNING_WEBENGINE_VERSIONS"
        fi
    fi
    if [[ "$MACOS_SIGNING_IDENTITY" == "-" ]]; then
        codesign --force --deep --sign - "$SIGNING_APP"
    else
        codesign \
            --force \
            --deep \
            --options runtime \
            --timestamp \
            --entitlements "$MACOS_ENTITLEMENTS" \
            --sign "$MACOS_SIGNING_IDENTITY" \
            "$SIGNING_APP"
    fi
    codesign --verify --deep --strict "$SIGNING_APP"

    # Leave the signed copy in dist, never the intermediate whose signature was
    # broken by the steps above: release zips are made from an app that verifies.
    if [[ -d "$WEBENGINE_VERSIONS" ]]; then
        chmod u+w "$WEBENGINE_VERSIONS"
    fi
    rm -rf "$APP_PATH"
    ditto --norsrc "$SIGNING_APP" "$APP_PATH"
    codesign --verify --deep --strict "$APP_PATH"

    if [[ "$INSTALLED_APP" != *.app ]] || \
        [[ "$INSTALLED_APP" == "/" ]] || \
        [[ "$INSTALLED_APP" == "$HOME" ]] || \
        [[ "$INSTALLED_APP" == "$HOME/Applications" ]]; then
        echo "Unsafe application install path: $INSTALLED_APP"
        exit 1
    fi
    mkdir -p "$(dirname "$INSTALLED_APP")"
    INSTALLED_WEBENGINE_VERSIONS="$INSTALLED_APP/Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework/Versions"
    if [[ -d "$INSTALLED_WEBENGINE_VERSIONS" ]]; then
        chmod u+w "$INSTALLED_WEBENGINE_VERSIONS"
    fi
    rm -rf "$INSTALLED_APP"
    ditto --norsrc "$SIGNING_APP" "$INSTALLED_APP"
    if [[ -d "$INSTALLED_WEBENGINE_VERSIONS" ]]; then
        chmod 0555 "$INSTALLED_WEBENGINE_VERSIONS"
    fi
    codesign --verify --deep --strict "$INSTALLED_APP"

    if [[ -L "$LOCAL_APP_LINK" ]]; then
        rm "$LOCAL_APP_LINK"
    elif [[ -e "$LOCAL_APP_LINK" ]]; then
        echo "Cannot create local app link because $LOCAL_APP_LINK already exists."
        exit 1
    fi
    # A launcher beside the Python entry point is only needed when the app
    # is installed outside the project folder.
    if [[ "$INSTALLED_APP" != "$PROJECT_APP" ]]; then
        ln -s "$INSTALLED_APP" "$LOCAL_APP_LINK"
    else
        LOCAL_APP_LINK="$INSTALLED_APP"
    fi
fi

echo
echo "Built package: $APP_PATH"
echo "Signed app: $INSTALLED_APP"
echo "Local launcher: $LOCAL_APP_LINK"
echo "Version: $APP_VERSION"
echo "Signing identity: $MACOS_SIGNING_IDENTITY"
