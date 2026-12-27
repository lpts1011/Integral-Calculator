# Integral Calculator Desktop

[Open the web calculator](https://lpts1011.github.io/Integral-Calculator-Web/) · [Web repository and support](https://github.com/lpts1011/Integral-Calculator-Web)

[![Tests](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Calculator/actions/workflows/test.yml)
[![Windows build](https://github.com/lpts1011/Integral-Calculator/actions/workflows/windows.yml/badge.svg?branch=main)](https://github.com/lpts1011/Integral-Calculator/actions/workflows/windows.yml)
[![Latest release](https://img.shields.io/github/v/release/lpts1011/Integral-Calculator)](https://github.com/lpts1011/Integral-Calculator/releases/latest)
[![Python 3.13 | 3.14](https://img.shields.io/badge/python-3.13%20%7C%203.14-blue)](https://www.python.org/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-261230)](https://docs.astral.sh/ruff/)
[![License: GPL v3](https://img.shields.io/badge/license-GPL%20v3-blue)](LICENSE)

![Integral Calculator with the integral of x sin(x) from 0 to 2π: the exact result −2π, confirmed by FriCAS, the graph with positive and negative area, and the worked steps with three methods to choose from](docs/images/integral-calculator-main.png)

**v10.6 · Milestone Edition** for macOS calculates definite,
indefinite and improper integrals. It shows exact results when possible,
numerical estimates, steps and interactive graphs. History and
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

The steps explain the rules they can verify, including repeated integration by
parts, trigonometric substitution, partial fractions and piecewise integration.

The macOS app includes [FriCAS](https://fricas.github.io/) and
[Giac](https://www-fourier.univ-grenoble-alpes.fr/~parisse/giac.html).
Indefinite integrals come from the checked teaching rules when they apply and
otherwise from FriCAS, whose integrator solves more antiderivatives than the
other engines here. For a definite integral, FriCAS computes the value beside
the main calculation, and a FriCAS verification row says whether it agrees,
found an exact value the main result lacks, or gives a different value. A verified
FriCAS formula can fill an empty exact result. FriCAS
and Giac answers, and every indefinite answer for an odd root, are checked
before they are shown, and answers are labelled by source.

## Download

- **macOS** (Apple silicon, macOS 13 or later):
  [Integral-Calculator-Python-macOS-arm64-v10.6.zip](https://github.com/lpts1011/Integral-Calculator/releases/download/v10.6/Integral-Calculator-Python-macOS-arm64-v10.6.zip).
  Unzip it and open the app with right-click → **Open** the first time.
  The app is ad-hoc signed and has no Apple notarization.
- **Windows** (x64): v10.6 has no Windows build; the latest one is v10.0,
  [Integral-Calculator-Python-Windows-x64-v10.0.zip](https://github.com/lpts1011/Integral-Calculator/releases/download/v10.0/Integral-Calculator-Python-Windows-x64-v10.0.zip),
  without the draggable limits, parameter sliders and principal values.
  Unzip it and run `Integral_Calculator_Python.exe`. You can also build it with
  the **Build Windows EXE** workflow or `python/build_windows_app.bat`.
  The Windows build has no Giac or FriCAS, because neither has a Windows
  package; it uses SymPy and the Rubi teaching rules, and those two engines
  appear greyed out in complex mode.
- **Web**: [the browser calculator](https://lpts1011.github.io/Integral-Calculator-Web/)
  runs on any device.

See [CHANGELOG.md](CHANGELOG.md) for details of each release.

## Highlights

![The area animation halfway: the area above the x-axis is added in green, the area below it is subtracted in red, and a line of text shows the area so far](docs/images/area-animation.png)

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
- **Analysis** of every integral before it is calculated: singular points and
  how the integrand behaves there, where it is not real, convergence at
  infinite limits, odd or even symmetry and periods. A pole inside the interval
  makes the integral divergent at once. When such an integral has a **Cauchy
  principal value** (1/x on [−1, 1] has 0), it is shown under Divergent.
- **Drag the limits** on the graph: the shaded area and an approximate value
  follow the a and b lines, and letting go calculates the new integral.
  **Parameter rows** under the integral, each with a box and a slider, do the
  same for values such as `a = 2`. A parameter can appear in the function,
  either limit, or both. Each new letter starts at 1. Set its value in the row.
  For example, `a*x` from `0` to `a` with `a=5` gives `125/2`.
- **Any variable**: change the letter after d to integrate over t or θ, with x
  as a constant.
- **Integration Steps** explain why each step is allowed and offer several methods
  for one integral, including the symmetry argument and a numerical rule.
- **Complex Mode** (View menu or toolbar) is for choosing the tool yourself. Its
  **Symbolic** tab runs one engine (SymPy, the Rubi rules, FriCAS or Giac) with
  no fallback and withholds answers that fail verification; **Compare Engines**
  runs all four and lists each answer with its check. Its
  **Numerical** tab runs one method with an optional step size Δx.
- Numerical results report the method, evaluation count, convergence status, and
  a clearly labeled error estimate.
- Structural narrow-peak detection, bounded periodic singularity search,
  integrable endpoint singularities, and protection against Romberg aliasing.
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

From source, FriCAS is found in `python/build/fricas-wheel/runtime`, in a
directory named by `INTEGRAL_CALCULATOR_FRICAS_RUNTIME`, in an installed
`passagemath-fricas` wheel, or from Homebrew (`brew install fricas`). See
[python/PACKAGING.md](python/PACKAGING.md#fricas).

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

The project is released under the [GNU General Public License v3](LICENSE),
because the macOS app includes Giac, which is GPL software. It also includes
FriCAS (BSD-3-Clause) and ECL (LGPL-2.1-or-later). Vendored
dependencies keep their own licenses in [LICENSES](LICENSES), and the app
includes them.
