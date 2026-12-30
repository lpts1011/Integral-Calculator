# Integral Studio

One Mac app with two modes, switched at the top left or with ⌘1 and ⌘2:

![Canvas mode in three columns: a slider for a, a circle, a line and a cosine; the circle's special points with exact coordinates such as (3√2/2, 3√2/2); and an integral with its exact value, shaded area and steps](docs/images/canvas-mode.png)

- **Integral** is [Integral Calculator](https://github.com/lpts1011/Integral-Calculator): one integral at a time, with exact answers, steps, graph and animation.
- **Canvas** uses [IntegralCanvas 2.0](https://github.com/lpts1011/IntegralCanvas/tree/v2.0) for graphing functions, derivatives, equations, slope fields, sliders and integrals. Click a curve for its zeros, turning points and intersections, with exact coordinates where there are any.

**Open in Canvas** and **Open in Integral**, at the top right, take an integral from one mode to the other. ⌘S, ⌘K and the menus act on the mode that is shown.

Both use the same engines: SymPy, the Rubi rules, FriCAS and Giac. What stands in one mode stays there while you use the other. The app works offline, and everything stays on your computer.

![Integral mode: the integral of e^(−x) sin(3x) from 0 to π with its exact result, confirmed by FriCAS, the graph and the worked steps](docs/images/integral-mode.png)

## Working in Studio

- In Canvas, **⌘N** adds a sheet. Use the selector under the formulas to switch sheets. The File menu also lets you rename or delete a sheet. **Clear Current Sheet** is separate and can be undone.
- Drag a line number to reorder formulas or focus the number and use the arrow keys. Canvas uses Rust for curve sampling and shading, and reuses plotted segments for hit testing.
- **⇧⌘O** opens the current integral in the other mode. When a parameter name is already in use with a different value, Studio substitutes the original values in both the function and its limits. The existing slider stays unchanged.
- Scroll over the graph of Integral or pinch on the trackpad to zoom at the mouse. **Home** goes back. Move over the graph to read x and f(x) on the curve. **Save Graph** writes PNG, SVG or PDF.
- **Show Steps** opens the steps in a window of their own. Choose a method there, and copy the explanations with the formulas in LaTeX.
- **Restore draft** brings back Integral's input after **Reset**, and unfinished input replaced by a transfer, an example or the history. Unfinished input is saved locally every few seconds, so it outlasts a crash.
- **⇧⌘G** expands the graph in either mode and restores the panels. Drag the dividers to resize them. In Canvas you can also use the arrow keys on a focused divider.
- **⇧⌘H** opens searchable history. In Integral, select a row to mark it as a favorite or delete it. The same calculation again replaces its earlier row. In Canvas, clearing can be undone for 15 seconds.
- **Copy result** offers the available exact answer, decimal and LaTeX in Integral.

## Download for Apple silicon · macOS 13 or later

[Download the latest published Mac build](https://github.com/lpts1011/IntegralStudio/releases/latest). Choose the macOS arm64 ZIP under Assets.

Unzip the archive and open `Integral Studio.app`. **Help > Check for Updates** asks GitHub whether there is a newer version, only when you choose it, and opens the download page. The build is ad hoc signed and has not been notarized by Apple.

Canvas saves its sheets and their individual graph views as you work, in `~/Library/Application Support/Peichi Li/Integral Studio/canvas.json`. What was saved by IntegralCanvas in a browser is not taken over. The last 200 calculations of Integral are kept in `integral-history.json` beside it, unless you delete them. Favorites are never dropped to make room.

## How it is put together

| File | What it does |
|---|---|
| `integral_studio.py` | Starts the window, an engine for Canvas, or the self-test |
| `studio_window.py` | The window: modes, menus, saving |
| `studio_calculator.py` | Integral Calculator's window with a history that is kept, and the exchange with Canvas |
| `studio_plot.py` | The graph of Integral: zoom, the value under the mouse, saving |
| `studio_steps.py` | The window with the steps |
| `studio_updates.py` | Help > Check for Updates |
| `canvas_server.py` | IntegralCanvas's server inside the app |
| `canvas_storage.py` | The file with Canvas's sheet |
| `studio_self_test.py` | Uses both modes without a visible window |

For development, Studio reads the sibling checkouts `../Integral-Calculator` and `../IntegralCanvas`. With the release source bundle, use the included snapshots instead:

```sh
export STUDIO_CALCULATOR="$PWD/build/sources/calculator/python"
export STUDIO_CANVAS="$PWD/build/sources/canvas"
~/.venvs/integral-calculator/bin/python integral_studio.py
```

## Build and test

The [complete source bundle](https://github.com/lpts1011/IntegralStudio/releases/latest) (the file ending in `-sources.zip`) includes the Studio code and the exact Calculator and Canvas build inputs, including the updated integration engine and offline browser assets. Run these commands from the extracted Studio folder with Python 3.14 and the macOS command-line tools installed.

```sh
python3.14 -m venv ~/.venvs/integral-calculator
export PYTHON_BIN="$HOME/.venvs/integral-calculator/bin/python"
"$PYTHON_BIN" -m pip install -r build/sources/calculator/python/requirements-ci.txt pyinstaller==6.21.0
"$PYTHON_BIN" -m pip install --no-deps passagemath-giac==10.8.16
export INTEGRAL_CALCULATOR_FRICAS_RUNTIME="$PWD/build/fricas-runtime"
"$PYTHON_BIN" -m pip install --no-deps --target "$INTEGRAL_CALCULATOR_FRICAS_RUNTIME" passagemath-fricas==10.8.16 passagemath-ecl==10.8.16
export STUDIO_CALCULATOR="$PWD/build/sources/calculator/python"
export STUDIO_CANVAS="$PWD/build/sources/canvas"

~/.venvs/integral-calculator/bin/python -m unittest discover -s tests
STUDIO_USE_SNAPSHOT=1 packaging/build_app.sh
"Integral Studio.app/Contents/MacOS/Integral Studio" --self-test /tmp/studio.json
```

When building from both sibling Git checkouts, omit `STUDIO_USE_SNAPSHOT` to refresh `build/sources` from the working trees. The app records their base commits and local-change flags in `Contents/Resources/SOURCES.json`.

## License

[GNU GPL v3](LICENSE), because Integral Calculator is part of the app. IntegralCanvas is under the MIT License. The licences of all parts are in the app under `Contents/Resources/LICENSES`.
