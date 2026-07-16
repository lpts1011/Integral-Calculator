# Integral Calculator Desktop

[Open the web calculator](https://lpts1011.github.io/Integral-Calculator-Web/) · [Web repository and support](https://github.com/lpts1011/Integral-Calculator-Web)

[![Tests](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml)
[![Windows build](https://github.com/lpts1011/Integral-Calculator/actions/workflows/windows.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Calculator/actions/workflows/windows.yml)
[![Latest release](https://img.shields.io/github/v/release/lpts1011/Integral-Calculator)](https://github.com/lpts1011/Integral-Calculator/releases/latest)
[![Python 3.13 | 3.14](https://img.shields.io/badge/python-3.13%20%7C%203.14-blue)](https://www.python.org/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-261230)](https://docs.astral.sh/ruff/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**v8.3 · Universal Edition** for macOS and Windows calculates definite,
indefinite and improper integrals. It shows exact results when possible,
numerical estimates, steps and interactive graphs. Math Tools, History and
area animations are included. The desktop app works offline.

The [browser calculator](https://github.com/lpts1011/Integral-Calculator-Web)
has its own source, tests, issues and releases. Each project can be built
without checking out the other.

**v5.1 Detailed Edition** includes advanced options, the signal-analysis
workspace and nine languages. It is available from
[Releases](https://github.com/lpts1011/Integral-Calculator/releases/tag/v5.1).

In Auto, a change of variables can now give an exact result with steps
for integrals such as ∫₀¹ ∛(∛x − 1) dx = −81/140. When only a numerical
estimate is available, the app checks for a short formula using two
high-precision methods. A recognition note marks these suggestions in
the result, history and steps. These suggestions still need independent proof.

## Download

- **macOS** (Apple silicon, macOS 13 or later):
  [Integral-Calculator-Python-macOS-arm64-v8.3.zip](https://github.com/lpts1011/Integral-Calculator/releases/download/v8.3/Integral-Calculator-Python-macOS-arm64-v8.3.zip).
  Unzip it and open the app with right-click → **Open** the first time.
  The app is ad-hoc signed and has no Apple notarization.
- **Windows** (x64):
  [Integral-Calculator-Python-Windows-x64-v8.3.zip](https://github.com/lpts1011/Integral-Calculator/releases/download/v8.3/Integral-Calculator-Python-Windows-x64-v8.3.zip).
  Unzip it and run `Integral_Calculator_Python.exe`.

See [CHANGELOG.md](CHANGELOG.md) for details of each release.

## Highlights

- One screen for definite, indefinite, and improper (∞) integrals, with parameters
  such as `a=2`.
- **Show Animation** explains a definite integral without calculus: area above
  the x-axis is added (green), area below it is subtracted (red), and the total
  is the integral. A slider sets the speed from 0.2× to 10×. Afterwards, move
  the mouse to see the area up to any point.
- **Auto** gives the exact result when possible; **More options** offers ten
  numerical methods (adaptive Gauss–Kronrod, oscillatory quadrature, adaptive
  Simpson, Romberg, Gaussian quadrature, fixed rules, and seeded Monte Carlo)
  and a side-by-side method comparison.
- Numerical results report the method, evaluation count, convergence status, and
  a clearly labeled error estimate.
- Structural narrow-peak detection, bounded periodic singularity search,
  integrable endpoint singularities, and protection against Romberg aliasing.
- Math Tools: area, area between curves, polar area, arc length and volume, and
  integration techniques
  (substitution and integration by parts).
- The steps of each result appear under the graph; earlier calculations are
  in the History window.
- Fully offline MathLive editor and math keyboard, adaptive graphs, and
  symbolic steps.
- On desktop, press Ctrl+Return (⌘↩ on macOS) to calculate. The status bar
  shows the method and elapsed time.

See [python/docs/ENGINEERING.md](python/docs/ENGINEERING.md) for workflows,
algorithm limits, and reproducible benchmark evidence.

## Run and test

Use Python 3.13 or 3.14 in a virtual environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements-ci.txt
cd python
python Integral_Calculator.py
python run_tests.py
python scripts/benchmark_integration.py
```

The project includes its local symbolic runtime. Bundled NumPy extensions target
compatible macOS Python ABIs; other source environments use the installed NumPy.
Desktop dependencies and builds are documented in
[python/PACKAGING.md](python/PACKAGING.md).

The Python suite includes integration, symbolic, editor bridge, UI,
worker cancellation/recovery, and packaging tests.

## Contributing

Bug reports, ideas and pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md) for setup, checks and how changes are made.

## Releases

[GitHub Releases](https://github.com/lpts1011/Integral-Calculator/releases) record
each version with its changes and source code; see [CHANGELOG.md](CHANGELOG.md)
for the full history. Built apps are linked under [Download](#download) and are
not attached to every release. Qt 6.11 requires macOS 13+. Windows builds are
available through the root Build Windows EXE workflow. Generated binary
artifacts stay outside Git history.

## License

Original project code uses the [MIT License](LICENSE). Vendored dependencies retain
their licenses in [LICENSES](LICENSES), and both desktop apps include them.
