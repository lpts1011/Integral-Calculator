# Packaging

This is about Integral Calculator on its own, whose last version was 10.6. Integral Studio is
built by `desktop/packaging/build_app.sh`; it needs the FriCAS runtime described below.

The desktop application uses PySide6, Qt WebEngine, and a fully local MathLive
bundle. It does not download editor code or fonts while running.

## Offline Math Editor Assets

The repository already contains the pinned MathLive bundle. To restore or
refresh that exact bundle from its npm package, run:

```bash
./scripts/vendor_mathlive.sh
```

The vendor script verifies MathLive `0.110.0`, writes the JavaScript checksum,
copies the required fonts, and preserves the license in the top-level
`LICENSES` folder. The macOS build bundles `math_editor/resources`
into the application, and put `LICENSE` and `LICENSES` in the app's
`LICENSES` folder.

## macOS `.app`

Build the local macOS desktop app from this folder:

```bash
./build_macos_app.sh
```

The script verifies that the selected Python contains PySide6, Qt WebEngine,
and PyInstaller before it can replace an installed app. When the dependencies
are in a specific environment, select it explicitly:

```bash
PYTHON_BIN=/path/to/environment/bin/python3 ./build_macos_app.sh
```

The build output is:

```text
dist/Integral_Calculator_Python.app
```

On macOS, Desktop folders managed by a file provider can immediately attach
Finder metadata that prevents code signing. The build script therefore signs a
metadata-free staging copy and installs the verified app at the top of the
project folder, next to `README.md`:

```text
Integral_Calculator_Python.app
```

Set `INTEGRAL_CALCULATOR_APP_PATH` before building to install it somewhere else,
for example `~/Applications/Integral_Calculator_Python.app`. The script then also
creates a clickable link to it beside the Python entry point. If the project
folder syncs to iCloud, the file provider re-adds Finder metadata to the
installed app and the final signature check fails, so install it outside
iCloud in that case.

If PyInstaller is missing, install it first:

```bash
python3 -m pip install --user pyinstaller
```

The app is ad-hoc signed for local macOS use. For public distribution outside
your own Mac, use an Apple Developer ID certificate and notarization.

## Public macOS `.dmg`

The recommended public distribution is a Developer ID-signed and Apple-notarized
disk image. This is a formal macOS release channel outside the Mac App Store and
does not require users to bypass Gatekeeper.

Prerequisites:

- Active Apple Developer Program membership.
- A `Developer ID Application` certificate installed in the login keychain.
- Notarization credentials saved in the keychain by `notarytool`.

Save the notarization credentials once. Use an app-specific Apple ID password;
never put that password in this repository or in a build script.

```bash
xcrun notarytool store-credentials "integral-calculator-notary" \
  --apple-id "YOUR_APPLE_ID" \
  --team-id "YOUR_TEAM_ID" \
  --password "YOUR_APP_SPECIFIC_PASSWORD"
```

Then create a formal release:

```bash
APP_VERSION=10.6 \
DEVELOPER_ID_APPLICATION="Developer ID Application: YOUR NAME (TEAM_ID)" \
NOTARY_PROFILE="integral-calculator-notary" \
./build_macos_release.sh
```

The release script deliberately refuses to run without both the Developer ID
certificate and the notarization keychain profile. It performs all of these
steps before producing an artifact:

1. Builds the current PySide6 application with the requested version.
2. Signs it with Hardened Runtime and the Qt WebEngine JIT entitlements.
3. Verifies the complete application signature.
4. Creates a compressed DMG containing `Integral Calculator.app` and an
   `Applications` shortcut.
5. Signs the DMG, submits it to Apple's notary service, and waits for approval.
6. Staples and validates the notarization ticket.
7. Runs Gatekeeper assessment and prints the final SHA-256 checksum.

The finished disk image is written to `Main/release/`. The current build
environment produces an Apple-silicon `arm64` application; an Intel or
Universal 2 release requires a compatible Python and dependency build.

## Mac App Store

A Mac App Store edition is possible, but it is a separate second-stage release
target. Apple requires App Sandbox, App Store Connect metadata, review, and
App Store-managed updates. Qt WebEngine helper processes and JIT execution also
need dedicated sandbox entitlements and full regression testing. Keep the
Developer ID DMG target independent so App Store restrictions cannot change the
behavior of the direct-download edition.

## Giac

The macOS app bundles the `giac` program from the `passagemath-giac` wheel. Install it
with `pip install --no-deps passagemath-giac==10.8.16`; only the program and the
libraries it loads are used. `macos_app.spec` lists the program, and PyInstaller
collects its libraries into `Frameworks/passagemath_giac/.dylibs`. The packaged
self-test checks it under `giac`.

## FriCAS

The macOS app includes FriCAS from the `passagemath-fricas` and `passagemath-ecl`
wheels. Install the runtime once with
`pip install --no-deps --target build/fricas-wheel/runtime passagemath-fricas==10.8.16 passagemath-ecl==10.8.16`
(run in `python/`). `build_macos_app.sh` copies it to
`Contents/Resources/fricas-runtime` as plain files, leaving out Maxima, the FriCAS
sources, its help and graphics files and the wheel metadata (232 MB to 142 MB).
Set `INTEGRAL_CALCULATOR_FRICAS_RUNTIME` to copy another runtime, or
`INTEGRAL_CALCULATOR_BUNDLE_FRICAS=0` to build without FriCAS.

macOS examines each of FriCAS's ~1,400 compiled modules the first time any
process loads it, about 0.3 s each. On its first launch the app therefore loads
them all once in a separate low-priority process and leaves a marker in
`~/Library/Caches/Integral Calculator`; this took 7 minutes on the build machine.
Until then a FriCAS request can run out of time. The packaged self-test checks
FriCAS under `fricas`.

## Windows `.exe`

PyInstaller is not a cross-compiler, so build the Windows version on a Windows
computer.

From this folder on Windows, run:

```bat
build_windows_app.bat
```

The generated executable is:

```text
dist\Integral_Calculator_Python\Integral_Calculator_Python.exe
```

Keep the whole `dist\Integral_Calculator_Python` folder together when moving the
program to another Windows computer, because the `.exe` uses the DLLs and
Python packages beside it.

You can also build it from GitHub Actions from the repository root. Run the
`Build Windows EXE` workflow, then download the `Integral-Calculator-Windows`
artifact.

The Windows build has no Giac or FriCAS: `passagemath-giac`,
`passagemath-fricas` and `passagemath-ecl` publish macOS and Linux wheels only,
and the FriCAS session relies on POSIX process groups. Auto uses SymPy and the
Rubi teaching rules there, no FriCAS verification row appears, and complex mode
shows Giac and FriCAS greyed out. Windows packaging uses installed
platform-compatible NumPy rather than copying macOS native extensions; the
`hooks` folder keeps PyInstaller from collecting the vendored macOS copy.

## Runtime Stack

The production entry point is the PySide6 application. Matplotlib uses QtAgg,
and every mathematical expression field is rendered by the bundled MathLive
editor through Qt WebEngine. The retired Tkinter reference implementation has
been removed. Packaging still explicitly excludes Tk so it cannot return as an
accidental runtime dependency.

## Packaged runtime verification

The arm64 application requires macOS 13 or newer. Its Info.plist version and
minimum OS are set by `macos_app.spec`. Verify the actual installed runtime,
including its numerical engine, symbolic worker, and offline editor:

```sh
../Integral_Calculator_Python.app/Contents/MacOS/Integral_Calculator_Python \
  --self-test --self-test-output /tmp/integral-runtime-check.json
```

The same flags work with `python Integral_Calculator.py`. This test runs offscreen
and records checks in the requested JSON file; it exits with a nonzero status if
a check fails. The public v5 ZIP is ad-hoc signed and not Apple-notarized; the
Developer ID/notarization build path above requires the user's own credentials.


## Optional symbolic engines

The release app includes Giac and FriCAS. An app built without them can use
runtimes installed next to it; use a native Apple silicon Python 3.13 or 3.14.
Run these commands next to the extracted app and then reopen it:

```sh
python3 -m pip install --no-deps --target giac-runtime passagemath-giac==10.8.16
python3 -m pip install --no-deps --target fricas-runtime passagemath-fricas==10.8.16 passagemath-ecl==10.8.16
```

FriCAS installed with Homebrew can also be detected automatically. Remove an
optional runtime by moving its folder.

For local builds, Giac can be bundled from the pinned wheel. Set
INTEGRAL_CALCULATOR_BUNDLE_GIAC=0 to build the app with separate runtimes.
