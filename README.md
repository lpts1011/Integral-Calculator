# Integral Studio Web

**[Open Integral](https://lpts1011.github.io/Integral-Studio-Web/)** · **[Open Canvas](https://lpts1011.github.io/Integral-Studio-Web/?mode=canvas)**

[![Web checks and deployment](https://github.com/lpts1011/Integral-Studio-Web/actions/workflows/pages.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Studio-Web/actions/workflows/pages.yml)

[Desktop Studio](https://github.com/lpts1011/IntegralStudio) · [Integral Calculator Web](https://github.com/lpts1011/Integral-Calculator-Web) · [Contributing](CONTRIBUTING.md)

**Version 10.7** has two workspaces in the same retro interface. Calculate an integral with steps in **Integral**, then choose **Open in Canvas** to explore the graph. Integral mode grew out of Integral Calculator Web 9.4, which remains a [site of its own](https://lpts1011.github.io/Integral-Calculator-Web/).

Open **Mode**, **File**, **View** or **Help** for commands in the current workspace. Press **F10** to open the menu, use the arrow keys to move, **Enter** to choose and **Esc** to close. Some browsers reserve shortcuts such as **Ctrl/⌘+N**. Use **File → New Sheet** in Canvas in that case.

Opening Canvas directly starts its own workers. The Integral engine starts on the first switch to Integral. The exact attempt has an eight-second calculation budget in Integral and twenty seconds in Canvas. When a derivation takes longer than the answer, Integral shows the answer first and adds the steps when they are ready. Loading the engine and subsequent numerical fallback can take additional time.

## Integral

Try `exp(-x)*sin(3*x)` from `0` to `pi`, then choose **Calculate**. Leave both limits blank for an antiderivative. Use **More options** to compare SymPy, the Rubi rules, FriCAS and Giac, choose from ten numerical methods, or set a step size for fixed rules.

Drag **a** or **b** to preview a limit. Release to recalculate or press **Esc** to cancel. Move the upper limit of `sin(x)` halfway from `pi` to `0` and it snaps to `pi/2`, giving exactly `1`. The arrow keys adjust a focused limit.

Drag a parameter slider to preview the curve and signed area. Only the final calculation goes into history. Move over the curve to read its approximate value. Zoom with **+** and **−**, scroll over a point or pinch on a trackpad. Choose **Box zoom** and drag a rectangle, or hold Shift while dragging. Press Esc to cancel. Drag a zoomed view to pan. If a limit is off screen, click its edge label to bring it back into view.

Use the **←** and **→** buttons to revisit views. Double-click the graph or choose **Home** for the original view. Each new calculation starts its own view history.

Choose **Animate** to follow the signed area, then move the pointer to inspect it. Try `1/sqrt(x)` from `0` to `1`. At `x = 0.25` the area is `1`, half the total. Playback needs finite limits and a reliable numerical area. Divergent integrals remain ineligible even when a Cauchy principal value exists.

Try `1/x` from `-1` to `2`. The improper integral diverges. Its **Cauchy principal value** is `log(2)`. Open **Principal value** in the steps to see how the symmetric gap around zero shrinks. Studio checks interior poles on finite intervals and leaves the value out when it cannot verify it.

**Show Steps** opens the selected derivation in a separate dialog. Switch methods there without moving the original panel. Choose **Maximize** for more room and **Copy steps** to copy the problem, numbered explanations and formulas in LaTeX. If clipboard access is blocked, Studio selects the text for manual copying. Long formulas wrap between terms where possible.

**Copy result** offers the exact answer, decimal and LaTeX when available. **Ctrl/⌘+Enter** calculates and **Ctrl/⌘+Shift+M** toggles **More options**.

![Integral mode with an exact result, signed areas and integration by parts](docs/images/web-calculator.png)

## Canvas

Use **+** under the formula list to add a sheet. Select a sheet by name, rename it or delete it after confirmation. **New** clears only the current sheet. Previous work opens as Sheet 1. Each sheet remembers its lines, sliders and graph view. Undo and redo stay separate until the page reloads.

Drag a line number to reorder formulas, or focus it and use the up and down arrows. The Canvas 2.0 graph engine uses Rust compiled to WebAssembly for sampling and shading. Hover and selection reuse drawn segments. A JavaScript fallback keeps graphs working if the module is unavailable.

Choose **Open in Canvas**, then **Fit**. Drag the bounds or play the area animation. Enter functions, derivatives, implicit equations and slope fields on separate lines. Click a curve for zeros, turning points and intersections. Select an integral and choose **Open in Integral** to take it there with its sliders.

![Canvas showing a slider, a circle, a shaded integral with worked steps and the sheet selector](docs/images/web-canvas.png)

Parameters can appear in the integrand or either bound. Try `a*x` from `0` to `a` with `a=5`. If Canvas already defines `a=2`, the transfer uses `5*x` from `0` to `5`, preserving both the slider and the answer 125/2.

Use **Alt+1** or **Alt+2** to switch without transferring. **Ctrl/⌘+Shift+O** transfers, **Ctrl/⌘+Shift+G** toggles Graph only and **Ctrl/⌘+Shift+H** opens history where the browser allows those shortcuts. All actions are also available through buttons. The Canvas view has a direct link at `?mode=canvas`.

## Local and offline use

The site serves its own Python runtime, computation libraries, fonts and interface. Pyodide runs calculations in Web Workers on your device. There are no accounts or remote calculation requests. Drafts, favorites, history and the Canvas sheets use browser storage. Clearing site data removes them. Reloading a tab restores its own edited Integral draft. Opening a fresh tab starts with the latest shared draft. Integral and Canvas each share their calculation history across tabs. On browsers with Web Locks, simultaneous updates are serialized. All Canvas sheets share one saved workbook. Edit it in one tab at a time.

Open the site over HTTPS or localhost, calculate an integral with a graph and let the first downloads finish before going offline. The same offline cache serves both modes. A first visit, a browser that blocks storage or an evicted cache may require a connection.

<img src="docs/images/web-phone.png" alt="Integral mode on a narrow screen" width="300">

## Desktop parity

The goal is the same functionality and behavior as desktop Integral Studio. The browser build runs the same four engines: SymPy, the Rubi rules, FriCAS and Giac. FriCAS also checks each definite integral on its own after the answer is shown, in both workspaces. Every answer from FriCAS and Giac is checked numerically before it is shown. FriCAS loads in the background, on a phone when it is first needed. It is then kept for offline use. An integral that needs more than 600 MB of memory or seven seconds is left to the other engines. Both workspaces support dragging finite limits and following the running area. Integral keeps its SVG export. Canvas also supports interactive curves and intersections. Browser storage, clipboard, downloads and shortcuts follow browser permissions. The optional computation adapter is documented in [CONTRIBUTING.md](CONTRIBUTING.md).

## Build locally

Use Python 3.13 or 3.14 and Node.js 20 or later. Run these commands from the repository root.

```sh
python3 web/build.py --out web/dist
python3 web/tests/serve.py --port 8765
```

Open http://127.0.0.1:8765/. The first build fetches Pyodide and checks the files against `web/pyodide.lock.json`. Subsequent builds reuse `web/.pyodide-cache/`. With Python 3.14, the version in the browser, the build also compiles the engine, which then starts faster. Another version packs the sources. The complete static site is in `web/dist/`.

## Test and release

[CONTRIBUTING.md](CONTRIBUTING.md) covers checks, releases and deployment. See [CHANGELOG.md](CHANGELOG.md) for release history. The browser interface, calculation engine, tests and dependency locks all live in this repository.

## License

[GNU GPL v3](LICENSE), because Giac is part of the site. Giac's files and where its source is: [web/giac/SOURCE.md](web/giac/SOURCE.md). The same for FriCAS and ECL, which have licenses of their own: [web/fricas/SOURCE.md](web/fricas/SOURCE.md). The code that came from Integral Calculator Web and IntegralCanvas was published under the MIT License and stays available under it there. See [LICENSES](LICENSES) for third-party notices.
