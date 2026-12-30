#!/usr/bin/env bash
# Build the app from one snapshot of both sibling projects.
#
#     packaging/build_app.sh
#
# PYTHON_BIN names another Python with PySide6, passagemath-giac and PyInstaller. The
# steps after PyInstaller are those of Integral Calculator's build_macos_app.sh.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON_BIN:-$HOME/.venvs/integral-calculator/bin/python}"
CALCULATOR="$PWD/../Integral-Calculator"
FRICAS="${INTEGRAL_CALCULATOR_FRICAS_RUNTIME:-$CALCULATOR/python/build/fricas-wheel/runtime}"
APP="dist/Integral Studio.app"
OUTPUT="${STUDIO_OUTPUT:-$PWD}"
WEBENGINE="Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework"
export APP_VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' studio_window.py)"
export PYTHONDONTWRITEBYTECODE=1

if ! compgen -G "$FRICAS/sage_wheels/lib/fricas/target/*/bin/FRICASsys" >/dev/null; then
    echo "Missing the FriCAS runtime: $FRICAS"
    exit 1
fi
rm -rf dist

if [[ "${STUDIO_USE_SNAPSHOT:-0}" == 1 ]]; then
    test -f build/sources/SOURCES.json
    test -f build/sources/canvas/web/engine.zip
else
    "$PYTHON_BIN" packaging/collect.py
fi
# Without the calculator's folder first, its own copy of numpy is not found.
PYTHONPATH="$PWD/build/sources/calculator/python" \
    "$PYTHON_BIN" -m PyInstaller --clean --noconfirm --log-level WARN \
    --workpath build/pyinstaller --distpath dist packaging/IntegralStudio.spec
rm -rf "dist/Integral Studio"

# PySide6's wheel can hold an empty Versions/Resources, which PyInstaller takes for a
# version of the framework. That makes the signature invalid.
extra="$APP/$WEBENGINE/Versions/Resources"
if [[ -d "$APP/$WEBENGINE/Versions/A" && -d "$extra" ]]; then
    for part in Resources Helpers; do
        [[ -d "$extra/$part" ]] && ditto --norsrc "$extra/$part" "$APP/$WEBENGINE/Versions/A/$part"
    done
    rm -rf "$extra"
fi

# As plain files: PyInstaller would relink its 1,400 modules. Left out is what the
# calculator never uses.
runtime="$APP/Contents/Resources/fricas-runtime"
mkdir -p "$runtime"
target='sage_wheels/lib/fricas/target/*'
rsync -a --exclude 'sage_wheels/lib/maxima' --exclude "$target/src" \
    --exclude "$target/share/hypertex" --exclude "$target/share/spadhelp" \
    --exclude "$target/share/texmf" --exclude "$target/share/viewports" \
    --exclude 'sage/' --exclude '*.dist-info' "$FRICAS/" "$runtime/"

find "$APP" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$APP" \( -name '.DS_Store' -o -name '._*' \) -delete 2>/dev/null || true

# Signed outside the project, because iCloud and Finder add attributes that a
# signature does not allow.
signing="$(mktemp -d "${TMPDIR:-/tmp}/integral-studio-sign.XXXXXX")"
trap 'chmod -R u+w "$signing" 2>/dev/null; rm -rf "$signing"' EXIT
mkdir -p "$OUTPUT"
signed="$signing/Integral Studio.app"
ditto --norsrc "$APP" "$signed"
xattr -cr "$signed"
codesign --force --deep --sign - "$signed"
codesign --verify --deep --strict "$signed"
finished="$OUTPUT/Integral Studio.app"
while pgrep -qf "^$finished/Contents/MacOS/"; do
    echo "Waiting until Integral Studio is closed..."
    sleep 5
done
if [[ -e "$finished" ]]; then
    mv "$finished" "$(mktemp -d "$PWD/build/previous-app.XXXXXX")/"
fi
ditto --norsrc "$signed" "$finished"
# Prevent Qt adding Versions/Resources on startup and breaking the signature.
chmod 0555 "$finished/$WEBENGINE/Versions"
codesign --verify --deep --strict "$finished"
echo "Built $finished, version $APP_VERSION"
rm -rf dist build/pyinstaller
