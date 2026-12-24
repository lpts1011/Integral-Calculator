# Integral Studio Web, 10.0 to 10.7

The website before it became part of this repository in version 11.0.
Version 10.7 was finished but never went online by itself; what it added is in 11.0.

## [10.7] - 2026-12-30

### Added

- FriCAS runs in the browser, compiled to WebAssembly. The site now has the desktop's four engines: SymPy, the Rubi rules, FriCAS and Giac.
- **FriCAS verification** in both workspaces: FriCAS works a definite integral out on its own after the answer is shown, and says whether it agrees. Where there was only a number, its exact value completes the answer.
- Choose FriCAS alone under **More options** or in Canvas, and compare all four engines. Auto asks it for an antiderivative when no other engine has one, such as x/(eˣ − 1) or x/sinh(x).
- FriCAS is a download of 7.8 MB. It loads in the background, on a phone only when an integral needs it, and works offline once it has been used. No answer waits for it, and the calculator works without it.

## [10.6] - 2026-12-30

- Add classic Mode, File, View and Help menus with keyboard navigation and workspace-specific commands.
- Start Integral on demand when opening Canvas directly. Fetch the calculation archive while Python starts in both workspaces.
- Match desktop Integral's eight-second symbolic deadline and its shorter definite SymPy attempts. Keep the Canvas deadline at twenty seconds and engine comparisons at forty seconds.
- Show an answer as soon as it is known. Steps that take longer than about 1.5 s follow after it in Integral, with up to 30 s of their own. Calculate can start the next integral meanwhile. Cancel then keeps the answer. The answer is no longer lost when its steps take up the time limit.
- Pack the Python engine compiled for the browser's Python. Both workspaces start in 1.8 s instead of 3.0 s on a desktop computer. The engine download grows from 3.2 MB to 5.7 MB.
- Keep two rows of tools in Canvas on a phone. History, Examples, Graph Only, Help and New are in the menus.
- Prevent a delayed parameter refresh from overwriting a value being typed after calculation.

## [10.5] - 2026-12-30

### Added

- Bring the Canvas 2.0 graph engine and Studio 1.5 sheet controls to the browser. Add, switch, rename and delete sheets with independent views. Previous work opens as the first sheet.
- Reorder formulas by dragging a line number or using the arrow keys. Undo and redo are independent per sheet during a session.
- Use Rust WebAssembly for curve sampling, implicit contours and shading. Cache geometry for redraws and hit testing. Include the accelerator in the offline copy with JavaScript fallback.

### Fixed

- Preserve edits to slider endpoints when a result arrives before Enter.
- Release failed Canvas workers after the final startup retry and discard late calculation requests.

## [10.4] - 2026-12-29

### Fixed

- Keep Integral drafts separate on reload. Leaving an unchanged tab no longer overwrites an unfinished calculation in another tab.
- Apply history edits to the latest records in both workspaces and refresh open history windows across tabs.

### Added

- Show Steps opens a separate, maximizable window with method selection, wrapping and a copy action for the full derivation.
- Integral supports pointer-centred wheel and trackpad zoom, rectangle selection, previous and next views, double-click to reset and a live curve readout. Edge labels bring off-screen limits back into view.

## [10.3] - 2026-12-28

### Changed

- Integral snaps dragged limits to nearby integers, round numbers, multiples of π/4 and the reflection of the other limit. An untouched bound keeps its original expression.
- Parameter sliders preview the curve and signed area while moving, including when the parameter occurs in a bound. Releasing the slider runs the full calculation.
- Zoom and pan resample the function in the visible window. The SVG export follows the view.
- Area playback now handles integrable singularities on finite intervals in both directions. A separate numerical calculation checks the running total against the final answer before playback.

## [10.2] - 2026-12-28

### Added

- Drag finite limits in Integral, preview the signed area and release to recalculate. Use the arrow keys for smaller changes, or Esc to cancel a drag. The animation supports 18 speeds and follows the pointer after playback.
- Integral and Canvas show a verified Cauchy principal value alongside the divergent result. Integral includes separate worked steps, history and a copy option.
- Choose the exact answer, decimal or LaTeX in Copy result. Ctrl/⌘+Enter calculates, Ctrl/⌘+Shift+M toggles More options and F1 opens help where supported.

### Changed

- Auto gives SymPy an early chance on special functions and keeps verified Giac answers for high-degree rational integrals. It continues to prefer elementary real expressions when available.

## [10.1] - 2026-12-28

### Added

- Giac 2.1.0 runs in the browser beside SymPy and the Rubi rules, offline as well. It finds antiderivatives such as those of 1/(x⁸ + 1) and x³/(x¹⁰ + 1), and values such as 2ζ(3) for x²/(eˣ − 1) from 0 to ∞. Each answer is checked numerically first. Giac can be chosen under Engine and takes part in Compare Engines.

### Changed

- The site is under the GNU GPL v3, because Giac is.

### Fixed

- An integral opened in Integral from Canvas keeps its sliders. It used to arrive with the values filled in, such as sin(1x).
- In narrow windows the legend of the Canvas graph stands below the graph and no longer covers it.

## [10.0] - 2026-12-28

### Integral Studio Web

- Integral Studio Web is a new site beside [Integral Calculator Web](https://lpts1011.github.io/Integral-Calculator-Web/), whose engine and history it builds on. Each keeps its own offline copy. Integral and Canvas share one offline build and keep their state when switching modes.
- Move an integral between workspaces with its variable, parameters and bounds. Conflicting slider names keep their original values.
- Correct false divergence for near-critical powers and sine and cosine integrals with a reciprocal phase at zero.
- Explore functions, derivatives, implicit curves, slope fields, draggable bounds and animated signed area in Canvas.
- Search and favorite Integral history, recover a draft, copy results, resize panes, save an SVG and expand either graph.
- All computations run locally with SymPy, Rubi and numerical methods. A future computation service can provide a Worker-compatible port. No server is configured.

The versions below are those of Integral Calculator Web.

## [9.4] - 2026-12-24

### Added

- Worked steps for many more integrals of a calculus course. They cover quotients of sin and cos, hyperbolic functions, x = a·sin θ and its relatives, conjugates, inverse functions by parts, eˣ·(f + f′) and roots of hidden squares. Of 436 common integrals tried, 280 had a real derivation before; now all but one have, and that one has no elementary antiderivative.
- A divergent integral says why it diverges: where it is split, which antiderivative is used and which limit is not finite.
- An integral with an absolute value is split where the sign changes, and ln x on [0, 1] or 1/(5 + 4 cos x) on [0, 2π] is finished with limits, in pieces when the antiderivative jumps.

### Changed

- Every nested substitution has its own letter. The steps could say u = u + 1.
- Some exact values are plainer: ∫ dx/((x + 1)(x + 3)) from 0 to ∞ is ln(3)/2, not a Meijer G-function, and 1/(1 + sin x) integrates to tan x − sec x.

### Fixed

- A line in the steps could show the wrong integrand, such as ∫ (u − 1)/(u² + 1) du = ln(u² + 1).
- The steps for eˣ·sin x were missing when it was calculated again.

## [9.3] - 2026-12-23

### Added

- The letter after d can be changed. ∫ x·t² dt integrates over t with x as a constant. The answer, the steps and the graph use the chosen letter, which can also be Greek, such as θ. An empty box means x.
- A new icon, the same as the desktop app's: an integral sign beside a curve and the area under it, on plain dark blue.
- Each other letter in the function gets a row under the integral, with a value that can be typed (also as pi, sqrt(2) or 1/3) or dragged. It replaces the Parameters field. A new letter starts at 1, and a new value gives a new result at once.

### Changed

- A result that no longer matches the inputs is dimmed and says so.
- The analysis is under the results, so the steps have more room.
- Error estimates are written as 4.68·10⁻¹⁰ instead of 4.68e−10.

## [9.2] - 2026-12-23

### Added

- The calculator's own rules now answer integrals of the kind set in the MIT Integration Bee. They cover symmetry of the interval, x → 1/x, whole periods, endless sums over floor and ceil, Glasser's theorem on the whole line, residues, the beta function, and antiderivatives with roots or powers in the thousands. For example, ∫ dx/((x − 1)·∜(x³ + x)) has a closed form, x(1 − x)²⁰¹⁴ is integrated at once, and the integral of 1/(1 + tan²⁰¹⁷ x) from 0 to π/2 is π/4. Every antiderivative is differentiated back, and the result names the method used.
- More constants are recognised from a number, such as 2π²/3 − 73/12, Catalan's constant and ζ(3), in a fraction of the time.
- Well-known hard definite integrals get an exact value: ln²(sin x), ln Γ(x), ln(ln(tan x)) (Vardi), x/((e^(2πx) − 1)(1 + x²)) (Binet), ln(1 + x^(2+√3))/(1 + x) (Herglotz) and others. More combinations of π, logarithms, ζ(3), Γ(1/4), Γ(1/3) and Euler's constant are recognised, and so are logarithms and arctangents of roots, such as 4π·arctan(1/√φ).
- Two more rules: Frullani's theorem, as in ∫ (arctan(πx) − arctan x)/x dx = (π/2)·ln π on [0, ∞), and waves that fade by the same factor every period, such as e^(−2x)·|sin x|.
- More short answers come from the calculator's own rules: √(1 ± sin u) and √(1 ± cos u), products with ln|u| such as tan(x)·ln|sec x|, and roots of quotients such as √(x/(1 − x³)). The Bessel values J₀, J₁, I₀ and I₁ are recognised, so the integral of e^(sin x) from 0 to 2π is 2π·I₀(1).
- Rational functions of x and the root of a quadratic are integrated with Euler's substitutions. Nested roots such as √(x² + 1 + √(x⁴ + x² + 1)) are split into two simple roots, and x/√(x⁴ + 10x² − 96x − 71) has its known logarithm.
- Answers with thousands of digits are written as powers or factorials. The integral of x²⁰²⁴·log₂₀₂₄(x) from 0 to 2024 is 2024²⁰²⁵/2025 − 2024²⁰²⁵/(4100625·ln 2024), and the integral of (x − ⌊x⌋)/x from 1 to 2022 is 2021 − 2021·ln 2022 + ln(2021!).
- Glaisher's constant and Li₃(1 + i) are recognised, as in the integrals of x·ln Γ(x) and arctan(x)·ln(1 + x²)/x from 0 to 1. Glaisher can be typed.
- Catalan, EulerGamma and zeta(…) can be typed.

### Fixed

- Typing an exponent with more than one digit works. x^10 was read as x¹·0, which is 0, and x^12 as 2x, although the field showed x¹⁰ and x¹².
- After Reset or loading an example, typing x no longer brings back an old formula that ended in x.
- The integral of |sin(2018x)| from 0 to 2018π is 4036; it was shown as exactly 2/1009. An exact value that no numerical check could confirm is now compared with the calculator's own rules.
- A convergent integral is no longer called divergent when SymPy returns no number, as for e⁻ˣ·√(1 + cot²(arccos e⁻ˣ)) on [0, 1].
- Integrals over an infinite interval with fast-growing exponentials get their value instead of an error.
- Powers and rates in the thousands no longer stop the calculator for a minute or more.
- An answer with thousands of digits that has no short form gives a clear message.
- A root of a sum of waves, such as √(3 − 3·sin 4x), no longer keeps the calculator's own rules busy without end.
- Every part of a calculation now has its own time limit in the browser: the convergence check, the search for a derivation, the calculator's own rules and SymPy. A definite integral that keeps SymPy busy gets its number and a recognised form within the page's limit, instead of a restart after 20 seconds. tan(x)·ln|sec x| and (1 − 2x)/((1 + x)²·x^(2/3)) no longer reach the limit.

## [9.1] - 2026-12-22

### Added

- floor, ceil, mod, max and min. A definite integral is worked out exactly between the jumps: the integral of floor(x) from 0 to 7/2 is 9/2.

### Fixed

- A real integral no longer shows a complex "exact" value. The integral of ln(x)/(1 + x) from 0 to 1 is now −π²/12; it was shown with an imaginary part.
- Some integrals of |x| and √|x| showed a wrong "exact" value. The integral of 1/√|x − 1| from 0 to 2 is 4, not 2, and the integral of cos(x)/√|x| from −1 to −1/2 no longer has the wrong sign. An exact value is now also checked across such points.
- Integrals across a hole, a jump or an integrable singularity are calculated instead of refused, such as x/sin(x), atan(x)/x, 1/(1 + e^(1/x)) and ln|x|·cos(x) on [−1, 1]. The numerical methods split the interval there.
- Reading and analysing an input such as sin(64x)² no longer takes many seconds.
- Products with sign(…) no longer give the error "Unknown function: Eq".
- Typing log(x) works; the editor turned it into a logarithm with base x. Typing / after sin(x)² puts the whole function in the numerator, not only (x)², which was read as sin(x²).
- The integral of Γ(x) across 0 is reported as divergent.
- The fixed-step rules no longer claim a tiny error when every sample falls on the same phase of a wave or misses a narrow peak, and Romberg finds such a peak.
- The integral of ln²(x)/(1 + x²) from 0 to ∞ is shown as π³/8 instead of a form with i.
- The integral of ln(sin x) from 0 to π is recognised as −π·ln 2, and simple products such as π⁴/15 are recognised in a fraction of the time.

## [9.0] - 2026-12-21

### Added

- Inspect the domain, singularities, symmetry and periodicity. Show Steps explains each rule and offers alternative derivations when available.
- Use SymPy or Rubi rules from More options and compare the two engines. Failed checks keep the candidate out of the answer.
- Compare numerical methods against a shared reference. Preview the step size and see fixed-rule panels on the graph for up to 60 subintervals.
- The web edition runs locally in a browser worker and supports offline use.

## [8.3] - 2026-12-15

### Added

- Show Steps explains the integration rule before evaluating the result. It can show repeated integration by parts, substitutions, partial fractions, powers and quadratic radicals, piecewise integration and one-sided limits. For example, the integral of eˣ sin(x) shows both applications of integration by parts and how to solve for the original integral.

### Fixed

- Nested real odd roots keep exact answers across sign changes, including reversed and decimal bounds. For example, the integral of ∛(∛x − 1) from −1 to 1 is −99·∛2/70.
- Graphs display real roots in their familiar notation while evaluating the real branch.

## [8.2] - 2026-12-15

### Added

- Auto can derive exact answers by substitution and show the change of variable and bounds. The integral of ∛(∛x − 1) from 0 to 1 gives −81/140.
- When Auto obtains only a numerical value, it can identify simple forms using two independent high-precision calculations. The result and steps label these values as numerically recognised. If identification times out, the numerical answer is retained.

### Fixed

- Nested real powers preserve signs and check the domain of even roots before simplifying. On [−8, 0], the integral of √(x^(2/3)) is 12 and the integral of (x^(2/3))^(3/2) is 32.

## [8.1] - 2026-12-14

- [Open Integral Calculator Web](https://lpts1011.github.io/Integral-Calculator-Web/). Definite integrals, limits and parameters now use real odd roots for negative numbers.
- The integral of ∛(∛x − 1) from 0 to 1 now gives approximately −0.5785714286 and displays its graph. The integral of ∛x from −1 to 0 gives −3/4.
- Graphs and numerical methods now handle odd roots of functions that change sign between sample points. Even roots retain their usual domain restrictions.

## [8.0] - 2026-12-14

- [Open Integral Calculator Web](https://lpts1011.github.io/Integral-Calculator-Web/) on a computer or phone. Calculations, graphs and steps run on your device. After the first download, you can work offline.
- Insert fractions, powers, roots, functions, π and ∞ using the toolbar. Press Enter or choose Calculate to start.
- Improved handling of divergent integrals, very large or small exact results, and narrow Gaussian peaks.
- The web project now maintains its own engine, tests, offline cache and release history. It starts from [Integral Calculator v8.0](https://github.com/lpts1011/Integral-Calculator/releases/tag/v8.0).
