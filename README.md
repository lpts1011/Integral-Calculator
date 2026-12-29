# IntegralCanvas 2.0

A graphing calculator built around integrals. You type on the left, see graphs at the top right and read worked steps at the bottom right.

Functions and equations are drawn as you type. Integrals get an exact answer, worked steps and a shaded area. Sliders and limits can be dragged.

## New in 2.0

Rust accelerates graph sampling and integral shading. Move the pointer over a curve to reuse its drawn segments. Drag line numbers to reorder formulas and keep separate sheets with their own graph views. Earlier single-sheet saves open as Sheet 1.

## Start it

Extract the standalone ZIP first. A Git checkout needs the local runtime described below. Double-click `start.command`. It opens http://127.0.0.1:8791/ in your browser and needs Python 3. Everything stays on your computer. Close the Terminal window to stop it.

No internet is needed. After the page has been open once for about half a minute, the browser also keeps a copy (34 MB), so the address opens even when IntegralCanvas is not running.

## What you can type

| Line | Example |
|---|---|
| A curve | `y = tan(x)`, or just `x^2` |
| A named function | `f(x) = x sin(x)`, then `f(x)/2` in another line |
| A value with a slider | `a = 2`, then `a x` in another line |
| An equation in x and y | `x^2 + y^2 = 9` |
| Arithmetic | `f(3) + sqrt(2)` shows its value |
| A function in pieces | `Piecewise((x, x<1), (1, True))` |
| A derivative | `y = d/dx (x^2)`, or `f'(x)` and `f''(x)` for an `f(x)` in another line |
| An integral | `int`, then the limits, the function and the variable |

Drag the graph to move it, and scroll or pinch to zoom. The coloured square hides or shows a curve. Inequalities cannot be read yet.

An integral is solved as soon as you stop typing, and may use functions and values of other lines. Select its line to read the steps. Without limits, the dashed curve is the antiderivative with C = 0. An exact form is sought for at most 20 seconds; the number appears earlier.

A derivative reaches to the next + or −, so `d/dx x^2 + 3x` is 2x + 3x; brackets say it clearly. The formula that comes out of it stands under the line. Where a function has a corner or a jump, its derivative has no value. Derivatives of gamma and zeta cannot be drawn.

## Integral Calculator's engines

If the [Integral Calculator](https://github.com/lpts1011/Integral-Calculator) project lies beside this folder, its own code solves the integrals: SymPy, the Rubi rules, FriCAS and Giac. The status bar says which engine is in use. It is only read and run, never changed. `serve.py` looks for `../Integral-Calculator` (or the folder in `INTEGRAL_CALCULATOR_HOME`), its Python environment and the FriCAS that its app contains. Without it, SymPy and the Rubi rules run in the browser.

For the selected integral, **Method** chooses Auto or one of ten numerical methods, **Engine** lets one engine answer alone, and **Compare Methods** and **Compare Engines** run them all. FriCAS checks every definite integral on its own.

**Animation** shows how the area adds up, **Fit** shows the selected integral whatever its size, and **History**, **Examples** and **Math Keyboard** open as small windows.

## Saving

Use **+** below the formulas to add a sheet. Choose a sheet by name, use **Rename** to change its name, or **×** to delete it after confirmation. Each sheet retains its own undo and redo history until the page closes or reloads. Existing work opens as Sheet 1. **New** clears only the current sheet.

Drag a line number to reorder formulas, or focus the number and press the up or down arrow. Undo reverses a move. Colours, slider ranges and settings travel with the formula.

Lines, sliders and the view of each sheet are saved in the browser as you work, and come back when you open the page again. They belong to that browser and that address, and clearing the browser's data for the page removes them. The page was tested in the engines of Chrome and Safari.

## With the mouse

- **Sliders:** drag the slider under `a = 2`; the numbers at its ends can be changed. A letter without a value gets a button that adds one.
- **Limits:** drag the dashed line of a limit, or the tab at its foot. While you drag, the line shows a number (≈); let go for the exact answer. When the number would not be reliable, it says so instead.
- **Special points:** click a curve to see its zeros, highest and lowest points and intersections. Click beside it to hide them.
- **dy/dx = x − y** (or **y' = x − y**) draws a slope field. The boxes under the line set its domain and range; empty ones mean the whole graph. They take numbers, fractions and multiples of pi.
- An integral without limits has two switches: **f** shows the function, **F** its dashed antiderivative.
- **Undo** (⌘Z) takes back the last change, whatever it was: typing, a drag, a removed line, an example or a new sheet. **Redo** (⇧⌘Z) makes it again.
- **Copy** above the steps copies the answer as plain text, as LaTeX or as a number.

## Keys

| Key | What it does |
|---|---|
| Enter | New line below |
| Backspace in an empty line | Removes the line |
| Up, Down | Previous or next line |
| `int` | Inserts an integral |
| Tab in an integral | Lower limit, upper limit, function, variable |

The toolbar inserts the same things with the mouse. Leave both limits blank for an indefinite integral.

## Files that are not in Git

`web/pyodide/` (39 MB) runs Python in the browser. It is copied together with the engine from a local Integral-Calculator-Web that has been built once:

```sh
python3 tools/copy_engine.py ../Integral-Calculator-Web --commit a637f26
```

## Graph calculations

Python reads the formulas and handles symbolic mathematics. Rust runs in the browser as WebAssembly. It samples curves, separates branches at discontinuities and finds the contours of equations in two variables. JavaScript draws the results. No new server or installation is needed to use the calculator.

The reader can also send a short list of arithmetic operations for Rust to evaluate in batches. Each redraw uses the current slider values. Formulas outside this subset and the extra samples near a boundary use the existing JavaScript evaluator. If the module fails to load, the original JavaScript samplers take over.

The offline copy includes `web/numerics.wasm`. To change the module, install Rust with the `wasm32-unknown-unknown` target and run the following from the project root. The build uses no third-party crates. Keep the rebuilt file with its source.

```sh
tools/build_numerics.sh
PYTHON=~/.venvs/integral-calculator/bin/python node tools/bench_numerics.mjs
```

The benchmark compares both implementations at the same scale, checks the resulting coordinates and reports median computation times. Run it while other tests are idle. These timings exclude drawing and screen refresh.

To build the standalone ZIP and SHA-256 checksum in `dist/`, run `python3 tools/package.py` from a checkout with the local Pyodide files. The script verifies the runtime against `pyodide.lock.json`. The first launch builds the local engine archive.

## Test

```sh
PYTHON=~/.venvs/integral-calculator/bin/python npm test
```

`PYTHON` needs numpy and mpmath. The browser tests need Playwright 1.66 with its Chromium in `tests/page`. With Playwright's WebKit, the engine of Safari, the same tests run there:

```sh
cd tests/page && BROWSER=webkit npx playwright test
```

`tools/safari_check.swift` uses the page in the Mac's own WebKit; its first lines say how to run it.

## License

IntegralCanvas calls Integral Calculator, which is under the GNU GPL v3, as a separate program on your own computer. Shipping the two together would need the GPL for both.

[MIT](LICENSE). The formula editor is MathLive 0.110.0. The calculation engine in `engine/` comes from Integral-Calculator-Web and contains a modified SymPy. See [LICENSES](LICENSES).
