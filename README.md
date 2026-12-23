# IntegralCanvas

A graphing calculator built around integrals. You type on the left, see graphs at the top right and read worked steps at the bottom right.

**Status: stage 2 of 5, the graph.** Functions are drawn as you type. Integrals can be typed but not calculated yet.

## Start it

Double-click `start.command`. It opens http://127.0.0.1:8791/ in your browser and needs Python 3. Everything stays on your computer. Close the Terminal window to stop it.

To see how the finished screen should look, start it and open http://127.0.0.1:8791/?sample . That page shows fixed content; nothing on it is calculated.

## What you can type

| Line | Example |
|---|---|
| A curve | `y = tan(x)`, or just `x^2` |
| A named function | `f(x) = x sin(x)`, then `f(x)/2` in another line |
| A value | `a = 2`, then `a x` in another line |
| Arithmetic | `f(3) + sqrt(2)` shows its value |

Drag the graph to move it, and scroll or pinch to zoom. The coloured square hides or shows a curve. Equations in x and y, sliders and derivatives cannot be read yet.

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

## Test

```sh
PYTHON=~/.venvs/integral-calculator/bin/python npm test
```

`PYTHON` needs numpy and mpmath. The browser tests need Playwright 1.66 with its Chromium in `tests/page`.

## License

[MIT](LICENSE). The formula editor is MathLive 0.110.0. The calculation engine in `engine/` comes from Integral-Calculator-Web and contains a modified SymPy. See [LICENSES](LICENSES).
