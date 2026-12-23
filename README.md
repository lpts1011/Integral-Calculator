# IntegralCanvas

A graphing calculator built around integrals. You type on the left, see graphs at the top right and read worked steps at the bottom right.

**Status: stage 1 of 5, the screen.** You can type lines, resize the panels, and move and zoom the empty graph. Curves, answers and steps are not connected yet.

## Start it

Double-click `start.command`. It opens http://127.0.0.1:8791/ in your browser and needs Python 3. Everything stays on your computer. Close the Terminal window to stop it.

To see how the finished screen should look, start it and open http://127.0.0.1:8791/?sample . That page shows fixed content; nothing on it is calculated.

## Keys

| Key | What it does |
|---|---|
| Enter | New line below |
| Backspace in an empty line | Removes the line |
| Up, Down | Previous or next line |
| `int` | Inserts an integral |
| Tab in an integral | Lower limit, upper limit, function, variable |

The toolbar inserts the same things with the mouse. Leave both limits blank for an indefinite integral.

## Test

```sh
npm test
```

The browser tests need Playwright 1.66 with its Chromium in `tests/page`.

## License

[MIT](LICENSE). The formula editor is MathLive 0.110.0; see [LICENSES](LICENSES).
