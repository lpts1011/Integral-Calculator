# Integral Studio

*One program for what used to be five: Integral Calculator, its website, IntegralCanvas, Integral Studio and Integral Studio Web. Every earlier version is still here: [all versions](docs/VERSIONS.md).*

**[Open in the browser](https://lpts1011.github.io/Integral-Calculator/)** · **[Open Canvas](https://lpts1011.github.io/Integral-Calculator/?mode=canvas)** · **[Download for Mac](#download)**

[![Tests](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml)
[![Latest release](https://img.shields.io/github/v/release/lpts1011/Integral-Calculator)](https://github.com/lpts1011/Integral-Calculator/releases/latest)
[![License: GPL v3](https://img.shields.io/badge/license-GPL%20v3-blue)](LICENSE)

**v2.0.2 · Studio Edition** calculates definite, indefinite and improper integrals, shows how it is done, and draws the graph. It runs as a Mac app and in any browser, works offline, and keeps everything on your computer.

![Calculator mode: the integral of e^(−x) sin(3x) from 0 to π with its exact result, confirmed by FriCAS, the graph and the worked steps](docs/images/integral-mode.png)

## Two modes

**Calculator** is for one integral at a time.

- Exact answers where there are any, otherwise a number with an error estimate.
- Worked steps with the reason for each, often with several methods to choose from.
- Drag the limits on the graph, or a slider for a parameter such as `a`. Both can stand in the function and in the limits.
- An animation that adds the area above the axis and subtracts the area below it.
- Convergence is checked first. A divergent integral says why, and shows its Cauchy principal value where there is one.
- Choose one engine or numerical method yourself, or compare them all.

**Canvas** is a sheet for functions, derivatives, equations, slope fields, sliders and integrals.

- Click a curve for its zeros, turning points and intersections, with exact coordinates where there are any.
- Several sheets with views of their own, undo and redo, and a searchable history.
- **Open in Canvas** and **Open in Calculator** take an integral from one mode to the other.

![Canvas mode in three columns: a slider for a, a circle, a line and a cosine; the circle's special points with exact coordinates such as (3√2/2, 3√2/2); and an integral with its exact value, shaded area and steps](docs/images/canvas-mode.png)

## Four engines

[SymPy](https://www.sympy.org/), the [Rubi](https://rulebasedintegration.org/) rules, [FriCAS](https://fricas.github.io/) and [Giac](https://www-fourier.univ-grenoble-alpes.fr/~parisse/giac.html) work together, in the browser as well. Answers are checked: an antiderivative by differentiating it, a definite value against a separate numerical calculation. FriCAS also works out each definite integral on its own and says whether it agrees.

## Download

- **Mac** (Apple silicon, made for macOS 14 or later; it can start on macOS 13, which is not tested): [the latest release](https://github.com/lpts1011/Integral-Calculator/releases/latest), the ZIP with `macOS-arm64` in its name. Unzip it and open the app with right-click → **Open** the first time. It is signed ad hoc and not notarized by Apple.
- **Any other computer, tablet or phone**: [the website](https://lpts1011.github.io/Integral-Calculator/). After the first visit it works offline.
- **Windows**: the last desktop version is [v10.0](https://github.com/lpts1011/Integral-Calculator/releases/tag/v10.0). The Windows build has no Giac or FriCAS; it uses SymPy and the Rubi rules. The website has all four.

The Mac app saves sheets and history in `~/Library/Application Support/Peichi Li/Integral Studio`, and takes over what Integral Studio 1.x saved there. **Help > Check for Updates** asks GitHub, only when you choose it.

## Versions

2.0.0 is the first version of the merged program. The app and the website share its number. The 70 releases before it have numbers from 0.1.0 to 1.10.7, which say what they were:

| Number | What it was |
|---|---|
| 0.x.y | Integral Calculator x.y for Mac and Windows |
| 1.1.y | Integral Studio 1.y for Mac |
| 1.2.0 | IntegralCanvas 2.0 |
| 1.8.y and 1.9.y | Integral Calculator Web 8.y and 9.y |
| 1.10.y | Integral Studio Web 10.y |

[All versions](docs/VERSIONS.md) with links, and [what changed](CHANGELOG.md).

## Where things are

| Folder | What is in it |
|---|---|
| `python/` | The engine, used by the app and the website, and the windows of the calculator |
| `python/browser/` | The four modules the browser needs instead: how Giac and FriCAS run, and the order of the engines |
| `desktop/` | Integral Studio for Mac |
| `web/` | The website. The Mac app shows its Canvas page too |
| `rust/` | Curve sampling and shading for Canvas, compiled to WebAssembly |
| `docs/` | [All versions](docs/VERSIONS.md), and the changes of the projects that were separate until 2.0.0 |

To run, test and build it yourself, see [CONTRIBUTING.md](CONTRIBUTING.md). 

## License

[GNU General Public License v3](LICENSE), because Giac is part of the app and of the site. Other parts keep their own licenses: see [LICENSES](LICENSES/README.md). Earlier versions of the website and of IntegralCanvas were published under the MIT License and stay available under it.
