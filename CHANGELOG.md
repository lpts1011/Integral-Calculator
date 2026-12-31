# Changelog

All notable changes. Since 2.0.0 versions are `MAJOR.MINOR.PATCH`, with tags such as `v2.0.0`, and the Mac app and the website have the same one.

The sections below 2.0.0 are those of Integral Calculator with its own numbers: 10.6 here is [0.10.6 in the common numbering](docs/VERSIONS.md). The other projects' changes are in [docs/history](docs/history).

| Major | Edition | What changed |
| --- | --- | --- |
| 2.0.0 | Studio Edition | The calculator, Canvas, the Mac app and the website are one program with one engine |
| 10 | Milestone Edition | Shared validation, verified exact results and a focused integral workspace |
| 9 | Expert Edition | Complex mode with a chosen engine or numerical method, FriCAS in the macOS app, and Windows again |
| 8 | Universal Edition | A browser calculator with offline support and the same engine as the desktop apps |
| 7 | Visual Edition | An animation of how the area adds up, and a line the mouse moves |
| 6 | Integrated Edition | One calculator screen, four Math Tools, two languages |
| 5 | Detailed Edition | Reliable numerical engine with full diagnostics, many tools, nine languages |
| 4 | | Complete source in the repository and the live math editor |
| 3 | | Math Tools workspace, first macOS app, bundled math engine |
| 2 | | Multi-module application with three integration tabs and tests |
| 1 | | Single-file Python program |

Releases before 4.0 were renumbered on 2026-11-03 so that each major number marks
one generation: 2.0–2.6 became 1.1–1.7, 2.7–2.9 became 2.0–2.2, 3.1-beta became
3.0-beta, 3.1 became 3.0, and 3.2 became 3.1.

## [Unreleased]

## [2.0.7] - 2027-01-01

### Removed

- The menu bar File, View, Help on the website. Everything in it has a button already, and the keys still work: rest the mouse on a button to see its key. The Mac app keeps its menus at the top of the screen, as every Mac app has.
- The history, in both modes, on the website and in the app. Nothing is recorded any more. **Restore draft** still brings back the input that was replaced or reset.

### Changed

- Every change is tested once, in its pull request. What is merged has the same files, so main and the publication of the website only look up that they passed.

## [2.0.6] - 2027-01-01

Two more reviews of the mathematics found about 30 kinds of errors and gaps, most of them older than 2.0.4. Each one was reproduced and has a test. The Mac app also gets what 2.0.5 brought to the website.

### Fixed

- Narrow peaks inside any function: exp(−10^6(sin(x) − 1/3)²), 1/(1 + (10^5(x − 1/3))^10), cos(x − 1/3)^(10^8), tents written with max, and peaks repeated by floor. The integral of 2 + 1000·max(0, 1 − 10^6|x − 1/3|) over [0, 1] was shown as exactly 2.
- Where there are more narrow peaks than can be looked at one by one, no number is shown. Before, the first 40 were added up.
- Verdicts on convergence: faint poles such as 1 + e^(−x²)/(x − 12), poles far out, signs that change only beyond 10^24, waves with a tiny mean, and areas that fall almost like 1/n. Where nothing is proved, no verdict is given.
- Sums over periods of integrands such as 1/(x²(1.0001 + cos(x))) had wrong digits.
- Tails below 10^−200 and values next to 1, such as erf(25), keep their digits. The decimal belongs to the formula beside it.
- A small value is no longer called exactly 0 without a reason: e^cos(x)·cos(23x) over [0, 2π] is 2.9·10^−29.
- Antiderivatives that jump where the integrand is continuous say so in more cases, such as √(x² + x⁴) and |sin(x)|.
- Limits that equal a singular point but are written differently, and decimal coefficients, are treated exactly.

### Changed

- Some integrals that had an answer by samples only have none now.

## [2.0.5] - 2026-12-31

### Added

- Canvas shows the exact value of a number beside its decimal: sin(π/4) is √2/2 ≈ 0.7071067812, and 1/3 + 1/4 is 7/12 ≈ 0.5833333333. A form that only repeats what was typed, such as ln(2), or that is too long to read is left out.
- A button in Canvas switches between radians (RAD) and degrees (DEG), for numbers, curves, integrals and inverse functions. The choice is saved. Integrals from the calculator, examples and older history entries bring their own unit, and Canvas says so when it changes.

### Changed

- Canvas works out sums and differences of plain numbers such as 3 − 2, and writes "undefined" for 1/0 and tan(π/2).

## [2.0.4] - 2026-12-31

A review of the mathematics found 23 kinds of errors and gaps in 2.0.3. All of them were confirmed. No wrong answer from it is left, in the app or on the website; one integral that is known to converge, 1/(√x + sin(x))³ from 4 to ∞, still has no number.

### Fixed

- Divergent integrals that were shown as 0 or as another number: a pole between two limits that are the same floating-point number, such as 1/(x − 10^16), and tails such as 1/(x²/(1 + x/10^10) + sin(x)). Convergent ones that were called divergent, such as |x − √2|^(−0.9999999).
- Narrow peaks that every rule missed. The integral of 1 + 10^6·e^(−(10^6x − 123457)²) over [0, 1] was shown as exactly 1. The place and the width of a peak are read from the formula now, and wrong antiderivatives are tested there too.
- The decimal belongs to the formula beside it. For the integral of e^(−√x) from 60000 it was 10^−16 instead of 2·10^−104.
- A principal value that does not exist, such as that of 1/x + 1/(10^36·|x|), is not shown.
- Sums of floors with thousands of steps, waves that fit into the grid of Adaptive Simpson, and terms that cancel near a limit.
- The analysis names a symmetry, a power of growth and Dirichlet's test only where they are proved.
- Integrals with e^(−10^6x) could stop the website for a minute.

### Added

- Exact values for powers of x times ⌊1/x^q⌋, such as 1/x − ⌊1/x⌋, for e^(−x⁴) and for sin(e^(1/x))/x². Numbers for waves inside a formula, such as |sin(x)|/x² up to infinity.
- Most exact values that were called too complex are shown, in as many lines as they need.
- An antiderivative says where it holds: between its jumps, and with ln|u| where u is negative. A lesson splits where the integrand is infinite.

## [2.0.3] - 2026-12-31

### Removed

- The website's layout for phones. The site is made for computers: a phone shows the same page, only smaller. Narrow windows on a computer keep their layout.

### Fixed

- In a window under about 1250 pixels the name Calculator stood over the edge of its button.

## [2.0.2] - 2026-12-31

Everything that was there twice, or said something else than it did.

### Names

- The mode for one integral is called **Calculator** again, beside **Canvas**.
- Canvas: **New** is called **Clear**, because it empties the sheet. **+** and **New Sheet** add one.
- The same words in both modes and in the app: **Animate**, **Reset view**, **Save graph**, **Compare engines** and **Compare methods**.
- The key **log** was the same as **ln**. It is **log₁₀** now. Typing log(x) still means ln(x).

### Removed

- The menu Mode, which repeated the two buttons at the top. Their shortcuts stay.
- Show Steps, which repeated the steps under the graph. **Copy result** has **All steps** now.
- Complex Mode in the app. **More options** has the methods, the engines and the step size, as on the website.
- The row Total Time, which repeated the status bar, and the panel "Engine: browser" in Canvas.
- The second About window and the second name of the help in the app, and two buttons of the drawing library under the graph.

### Results

- A row that would only repeat the other is not shown: an antiderivative and a whole number stand there once.
- 0.25 is "= 0.25" when the answer is 1/4, not "≈ 0.25".
- A divergent integral no longer says "Exact Result: Not available" first.
- The same method is not offered twice. For sin(x)·cos(x) there are two, u = sin(x) and u = cos(x).
- Choosing another method, engine or step marks the shown result as old.

### Fixed

- Compare engines and Compare methods keep the answer, the steps and the graph on the website.
- Open in Canvas and Open in Calculator take the method, the engine and the step along.
- A click in the app's history only marks a row. Before, it replaced the input, also when you wanted to delete the row. A double-click opens it.
- The website's calculator saves the graph as a PNG, as Canvas does.
- After Reset the app's status bar no longer shows the last method and time.
- App: an integral opened from the history or from Canvas right after typing could be shown while the typed one was calculated.

## [2.0.1] - 2026-12-31

### Changed

- The background is the silver gray of Integral Calculator again, instead of a yellowish gray. The dotted pattern in the app is gone.

### Answers with names

- Exact values such as Si(π), erf(1) and Ei(2) are shown instead of "too complex to read". A line under the answer says what the function is.

### Fixed

- Integrals of e^(−ax) with 1/x, ln(x) or 1/(x + 1) to infinity, such as e^(−x)/x on [1, ∞), were shown as −Ei(e^(iπ)) + 3iπ, which differs from the value by 2πi. They are −Ei(−1) ≈ 0.2194 now. The form was changed after it had been checked; now a simplified form must keep its value.
- Real answers are not written with i, also when the limits are reversed.
- On a slow phone the website gives SymPy a second turn before it settles for a number.

## [2.0.0] - 2026-12-31

Integral Calculator, IntegralCanvas, Integral Studio and their two websites are one program now: **Integral Studio**, as a Mac app and as a website, with one engine and one number. It follows Integral Calculator 10.6, Integral Studio 1.6 and Integral Studio Web 10.7.

### Convergence is decided, not guessed

- Whether an integral converges at a point or at infinity is now decided by exact limits, and for waves by Dirichlet's test. Before, a few samples were compared. Integrals such as x²·exp(1/x^(1/10)) on [0, 1], sign(sin x) on [0, ∞) and x/(x² − cos x) on [−1, 1] diverge; every earlier version gave them a value.
- Convergent integrals are no longer called divergent, such as cos(x)/x^(99/100) and sin(2/x)/x on [0, 1], or sin(1/x)/x on [0, ∞).
- The steps say what happens at each point, also where waves cancel.

### Numbers that hold

- A second numerical rule for difficult ends finds narrow peaks, slow tails and endless waves, and checks exact values against them. exp(−10⁶(1 − x))/√(1 − x) on [0, 1] and sin(1/x)/x on [−1, 1] had the wrong sign.
- On 1038 difficult integrals with known answers, the engine of the website answers 1017 correctly, says for 21 that it cannot, and gives no wrong value.

### Formulas are shown and read as they are

- Formulas from the history, the examples and Canvas appear correctly in Integral mode. sin(x)/x looked like the sine of a fraction, and 1/√x and ⌊x⌋ could not be calculated again on the website.
- A fraction typed after a function is its argument, as it looks: sin and then x/2 is sin(x/2). A power after a fraction belongs to the whole fraction.

### Added

- FriCAS runs in the browser. The website has the same four engines as the Mac app: SymPy, the Rubi rules, FriCAS and Giac.

### Changed

- One engine for the Mac app and the website. A correction in one is a correction in both.
- Canvas in the Mac app is the page of the website.
- Integrals of nested roots, such as ∛(∛x − 1) from −8 to 8, are answered at once.
- Check for Updates looks in this repository. The app takes over the sheets and the history of Integral Studio 1.x.

## [10.6] - 2026-12-27

Parameters now work in the lower and upper limits as well as the function. Try `a*x` from `0` to `a` with `a=5`. The exact answer is 125/2. Changing the slider updates the graph and both parts of the integral.

### Fixed

- A parameter used only in a limit keeps its row. Dragging one endpoint preserves the formula at the other end.
- History restores the original variable, parameter values and limits, including after a numerical method comparison.
- The Cancel button now reaches the numerical comparison in progress. Starting a new comparison gets a fresh cancellation signal.

### Changed

- Compare Engines shows individual results as they arrive, with verification and copying.
- Auto checks convergence more carefully near singularities and on infinite intervals. The steps and result keep the exact sine-integral form for oscillatory examples where it is available.

## [10.5] - 2026-12-24

### Added

- Worked steps for many more integrals of a calculus course. They cover quotients of sin and cos, hyperbolic functions, x = a·sin θ and its relatives, conjugates, inverse functions by parts, eˣ·(f + f′) and roots of hidden squares. Of 436 common integrals tried, 280 had a real derivation before; now all but one have, and that one has no elementary antiderivative.
- A divergent integral says why it diverges: where it is split, which antiderivative is used and which limit is not finite.
- An integral with an absolute value is split where the sign changes, and ln x on [0, 1] or 1/(5 + 4 cos x) on [0, 2π] is finished with limits, in pieces when the antiderivative jumps.

### Changed

- Every nested substitution has its own letter. The steps could say u = u + 1.
- The first derivation appears at once; other methods follow when they are found.
- Some exact values are plainer: ∫ dx/((x + 1)(x + 3)) from 0 to ∞ is ln(3)/2, not a Meijer G-function, and 1/(1 + sin x) integrates to tan x − sec x.

### Fixed

- A line in the steps could show the wrong integrand, such as ∫ (u − 1)/(u² + 1) du = ln(u² + 1).
- The steps for eˣ·sin x were missing when it was calculated again.
- Show Steps in the View menu printed \n instead of new lines.

## [10.4] - 2026-12-23

### Added

- The letter after d can be changed. ∫ x·t² dt integrates over t with x as a constant. The answer, the steps, the graph and the history use the chosen letter, which can also be Greek, such as θ. An empty box means x.
- The app has its own icon: an integral sign beside a curve and the area under it.

### Changed

- The Parameters field is gone. Each other letter in the function gets one row under the integral, with a value that can be typed (also as pi, sqrt(2) or 1/3) or dragged. A new letter starts at 1.
- A result that no longer matches the inputs is dimmed and says so. The graph could show a = 348 while the field said a = 1.
- The animation controls sit beside the graph's toolbar, which has smaller buttons, and the analysis is under the results, so the steps have more room.
- Show Steps is no longer in the toolbar, as the steps are always under the graph. The View menu still opens them as text to copy.
- In complex mode the left column scrolls instead of making the window taller than the screen.

## [10.3] - 2026-12-23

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
- floor, ceil, mod, max and min. A definite integral is worked out exactly between the jumps: the integral of floor(x) from 0 to 7/2 is 9/2.

### Fixed

- Typing an exponent with more than one digit works. x^10 was read as x¹·0, which is 0, and x^12 as 2x, although the field showed x¹⁰ and x¹².
- After Reset or loading an example, typing x no longer brings back an old formula that ended in x.
- The integral of |sin(2018x)| from 0 to 2018π is 4036; it was shown as exactly 2/1009. An exact value that no numerical check could confirm is now compared with the calculator's own rules.
- A convergent integral is no longer called divergent when SymPy returns no number, as for e⁻ˣ·√(1 + cot²(arccos e⁻ˣ)) on [0, 1].
- Integrals over an infinite interval with fast-growing exponentials get their value instead of an error.
- Powers and rates in the thousands no longer stop the calculator for a minute or more.
- An answer with thousands of digits that has no short form gives a clear message.
- A root of a sum of waves, such as √(3 − 3·sin 4x), no longer keeps the calculator's own rules busy without end.
- Integrals with ln|u|, such as tan(x)·ln|sec x|, are answered at once instead of after about ten seconds.
- Some integrals of |x| and √|x| showed a wrong "exact" value. The integral of 1/√|x − 1| from 0 to 2 is 4, not 2, and the integral of cos(x)/√|x| from −1 to −1/2 no longer has the wrong sign. An exact value is now also checked across such points.
- Integrals across a hole, a jump or an integrable singularity are calculated instead of refused, such as x/sin(x), atan(x)/x, 1/(1 + e^(1/x)) and ln|x|·cos(x) on [−1, 1]. The numerical methods split the interval there.
- The window no longer freezes while it reads an input such as sin(64x)².
- Products with sign(…) no longer give the error "Unknown function: Eq".
- Typing log(x) works; the editor turned it into a logarithm with base x. Typing / after sin(x)² puts the whole function in the numerator, not only (x)², which was read as sin(x²).
- The integral of Γ(x) across 0 is reported as divergent.
- The fixed-step rules no longer claim a tiny error when every sample falls on the same phase of a wave or misses a narrow peak, and Romberg finds such a peak.
- The integral of ln²(x)/(1 + x²) from 0 to ∞ is shown as π³/8 instead of a form with i.
- The integral of ln(sin x) from 0 to π is recognised as −π·ln 2, and simple products such as π⁴/15 are recognised in a fraction of the time.

### Changed

- The calculator's own rules run in a second process while SymPy is still busy, instead of waiting for SymPy and Giac to give up. On 1/(1 + √((2012 − x)/x)) from 1 to 2011 the answer takes 0.7 s instead of 6. Simple integrals never start the second process.
- Sums over thousands of steps of floor and ceil are added about three times as fast.

## [10.2] - 2026-12-22

Correct exact values and limits, and faster answers for some definite integrals.

### Changed

- A definite integral gives SymPy a 2-second first turn, then asks Giac and the
  recognition of known constants, and only then gives SymPy the rest of its
  time. ln(1+x)/(1+x²) on [0, 1] now shows π·ln(2)/8 in under 3 s, not 8.

### Fixed

- A real integral no longer shows a complex "exact" value. SymPy gave
  ln(x)/(1+x) on [0, 1] a form with an imaginary part, and the numerical check
  skipped it; the value is now −π²/12.
- Dragged limits and slider values keep enough digits for the visible range. On
  [100, 101], letting go at 100.5 wrote 100. Values close to a tenth of the
  range, such as 0.499, now snap to 0.5.
- The preview shows 0 when positive and negative areas cancel, not 1.1e-16.
- The macOS build leaves the signed app in `python/dist`, so a release zip made
  from it passes signature verification.

## [10.1] - 2026-12-21

Work directly on the graph: drag the limits, move the parameters, and see the
Cauchy principal value of an integral that diverges at a pole inside it.

### Added

- Drag the a and b lines on the graph to change the limits. While dragging, the
  shaded area follows and a corner label shows the approximate value; on release
  the limits are written into the fields (snapping to integers, multiples of π/4
  or −a when close) and the integral is calculated again. The graph leaves 10 %
  room on each side so the lines can be grabbed. Only the shading and the limit
  lines are redrawn while dragging (about 22 ms a frame).
- Parameter sliders under the graph, one for each parameter with a numeric
  value. Dragging previews the graph; letting go writes the value and
  recalculates. Each range starts at the value ± 5 and can be typed in.
- The Cauchy principal value of an integral that diverges at poles inside a
  finite interval, shown under Divergent (for 1/x on [−1, 1] it is 0), with two
  steps in Show Steps and a note in the History. It is never shown as the value
  of the integral. It is recognised from π, ln 2, ln 3, ln 5, ln 7, √2 and √3
  with one integer-relation search, and SymPy's exact form is used for rational
  integrands, so it usually arrives in well under a second.

## [10.0] - 2026-12-18

The tenth generation is about trusting the answer: one scheduler analyses every
integral before any engine runs, every candidate answer passes one shared
check, and the steps explain themselves.

### Added

- **Analysis** above the steps, for every integral. It names the points where
  the integrand is not continuous and says how it behaves there (a pole that
  makes the integral diverge, an integrable singularity, a bounded jump), the
  parts of the interval where the integrand is not real, how it decays at an
  infinite limit, and any odd or even symmetry or whole number of periods. For
  an antiderivative it gives the intervals on which it holds.
- A pole inside the interval now makes the result divergent in Auto and in
  every Complex Mode engine before any engine runs, so ∫₋₁¹ 1/x² dx and
  ∫₀³ tan x dx are divergent and never F(b) − F(a).
- An odd integrand on an interval symmetric about 0 whose parts converge is
  exactly 0, labelled "Exact by symmetry".
- **Several methods** in Show Steps, up to five, chosen with buttons above the
  steps: other checked derivations (another substitution, integration by
  parts with another u), the symmetry argument, and the composite Simpson rule
  beside the exact value.
- **An explanation for every step.** Substitution and integration by parts
  name their own u, du, dv and v; every other step says which rule or
  identity allows it.
- **Compare Engines** in Complex Mode's Symbolic tab runs SymPy, the Rubi
  rules, FriCAS and Giac on the same integral and lists each answer, its time
  and its check, with a line saying whether the checked engines agree. An
  answer that failed the check is listed there, marked, and nowhere else.

### Changed

- One scheduler (`integral_dispatcher.py`) runs every calculation: Auto,
  Complex Mode's chosen engine and Compare Engines. It analyses the integral,
  plans the engines by the kind of integral and integrand and by cost (SymPy at
  once for a rational antiderivative, FriCAS early for roots and special
  functions, Giac and value recognition last), checks each answer, and takes
  the first that passes, going on to the next engine when one fails.
- Every candidate answer, from any engine and any path, is judged by one check
  (`verification.py`): an antiderivative must differentiate back to the
  integrand on the real branch, and a definite value must agree with an
  independent numerical value, taken across singular points when needed.
  SymPy's antiderivatives are now checked too.
- Complex Mode no longer shows an answer that fails the check; the result says
  that the engine's answer did not pass. A time-out, no closed form, a failed
  check and divergence are reported as different outcomes.
- A FriCAS value that passes the check now fills an Auto result that had only a
  number.
- Compare Methods marks the most accurate method only when every method was
  measured against the same reference value, and no longer reads the step box
  of a method that does not use it.
- An infinite limit in the Numerical tab now says to use the Symbolic tab.
- All four symbolic engines stay. Each solves integrals the others do not.
- The macOS app leaves out the Qt Quick, QML, 3D, charts, multimedia and other
  Qt frameworks it never uses.

### Removed

- Math Tools (area, area between curves, polar area, arc length and volume, and
  integration techniques). Examples stay on the toolbar and in Help.

## [9.0] - 2026-12-18

### Added

- The macOS app includes FriCAS. It stays running in the background, so a request takes a fraction of a second.
- A FriCAS verification row for definite integrals in Auto. FriCAS computes the value beside the main calculation, which never waits for it, and the row says whether it agrees, found an exact value, gives a different value, found no closed form, or ran out of time. The verdict is added to the history.
- FriCAS answers with Fresnel, exponential, logarithmic, sine and cosine integrals, the error function, dilogarithms, Gamma and Bessel functions are accepted after checking.
- Complex Mode (View menu, toolbar, Ctrl+Shift+M). It replaces the More options row with two tabs; the app remembers the mode, and simple mode works as before.
  - **Symbolic** runs one engine you choose: SymPy, the Rubi rules, FriCAS or Giac (KhiCAS). It never falls back to another engine or to a number. The answer is checked as in Auto, and an answer that fails the check is shown with a red warning. If the engine gives nothing, the result says why: no closed form, the Rubi rules do not cover the integral, or it ran out of time.
  - **Numerical** runs one method you choose with an optional step size Δx. Rectangle, Trapezoidal, Simpson, Simpson 3/8 and Monte Carlo use it; the adaptive methods choose their own steps. Compare Methods uses it too, and the result shows n and Δx.
- Complex mode explains its choices:
  - The Symbolic tab shows one card per engine with what it is good at; engines that are not installed are greyed out. The result says whether the answer was checked numerically (green), could not be checked, or failed the check (red).
  - The Numerical tab shows the chosen method's formula and how fast its error falls, and previews what Δx does before you calculate (n, Simpson's even n, Monte Carlo's samples).
  - After Rectangle (midpoint), Trapezoidal, Simpson or Simpson 3/8, the graph shows the rectangles, trapezoids, parabolas or cubic pieces actually used, up to 60 subintervals.
  - Compare Methods lists the most accurate method first and marks the most accurate and the fastest.
- The Windows build is back. It has no Giac or FriCAS, which have no Windows packages; it uses SymPy and the Rubi rules.

### Changed

- Indefinite integrals come from the checked teaching rules when they apply, so the answer is the last line of the steps; otherwise from FriCAS, then SymPy and Giac.
- Odd roots such as x^(1/5)/(1+x) and tan(x)^(1/3) are sent to FriCAS; every indefinite answer for an odd root, whichever engine found it, must be right for negative x too.
- On the first launch after installing, the app loads FriCAS's compiled modules once in the background (several minutes, at low priority). Until then FriCAS can run out of time; the other engines still answer.
- When Auto's exact search for a definite or improper integral takes more than half a second, the numerical value is shown at once with "Looking for an exact form…", and the exact result replaces it when the search ends. ∫₀^2π sin(x²)eˣ dx now shows its value in about 0.5 s instead of 6–7 s. Cancelling keeps the value.
- Show Steps for an indefinite integral ends at the answer. The repeated "Find an antiderivative" line and the "Differentiate to verify" line are gone; every answer is still checked before it is shown.

## [8.5] - 2026-12-15

### Added

- Show Steps shows the integration rules it can verify, including substitution, partial fractions, cyclic integration by parts, trigonometric substitution, quadratic radicals, piecewise integrals and one-sided limits. For eˣ sin(x), it shows both applications of integration by parts and how to solve for the original integral.
- Auto can ask optional local Giac and FriCAS for exact results. It checks candidates before showing them and labels their source. Both runtimes can be installed beside the macOS app.

### Changed

- The desktop project uses the GNU General Public License v3. New desktop builds target macOS.

### Fixed

- Exact odd-root integrals survive sign changes and reversed or decimal limits. The integral of ∛(∛x − 1) from −1 to 1 is −99·∛2/70.
- Nested real odd roots simplify before integration. The graph preserves familiar root notation and evaluates on the real branch.

## [8.4] - 2026-12-15

### Fixed

- Evaluate nested real powers from the inside out before combining exponents. On [−8, 0], the integral of √(x^(2/3)) is 12 and the integral of (x^(2/3))^(3/2) is 32. Bounds, parameter values, numerical methods and graphs follow the same convention.
- Check the domain before cancelling an inner even root in a definite integral.

## [8.3] - 2026-12-14

### Added

- Auto can now change variables to evaluate integrals containing roots of a linear expression. For example, the integral of ∛(∛x − 1) from 0 to 1 gives −81/140 with the substitutions shown in Steps.
- When a definite integral has only a numerical answer, Auto can look for a simple formula using two independent high-precision integration methods. The results panel, Steps and History label recognised formulas as numerical inferences. If verification fails or takes too long, the numerical result remains available.

## [8.2] - 2026-12-14

### Fixed

- Definite integrals, bounds and parameters now use real odd roots of
  negative numbers. For example, ∫₀¹ ∛(∛x − 1) dx gives approximately
  −0.5785714286 and ∫₋₁⁰ ∛x dx gives −3/4.
- Numerical methods and graphs handle sign changes between sample points,
  including narrow intervals and periodic functions.

## [8.1] - 2026-12-14

### Changed

- Desktop development, testing and downloads now live in this project.
  The desktop app runs independently on macOS and Windows.
- [Integral Calculator Web](https://lpts1011.github.io/Integral-Calculator-Web/)
  has its own [source, issue tracker and releases](https://github.com/lpts1011/Integral-Calculator-Web).
  Bookmarks for the previous address continue to open the calculator.

## [8.0] - 2026-12-14

### Added

- [Use Integral Calculator in your browser](https://lpts1011.github.io/Integral-Calculator/).
  It runs calculations on your device and works offline once its files have
  finished downloading. You can add it to your Home Screen.
- The browser and desktop apps share the same calculation engine, integration
  steps and graphs. History, Math Tools and animations are available on desktop.
- Use the web toolbar to insert fractions, squares, roots, functions, π and ∞
  in the active field. Open Help for input examples.

### Fixed

- Keep the result and history consistent for divergent integrals. Improper
  integrals with a finite special-function answer now retain their value,
  including numbers outside the usual floating-point range.
- Split intervals around narrow Gaussian peaks when integrating oscillatory
  functions or falling back to numerical integration with infinite limits.
- Cancel stops Compare Methods during reference calculations and timed trials.

## [7.9] - 2026-12-12

### Added

- A status bar at the bottom of the window. It shows Ready or Calculating…, the
  method used and the time taken.

### Changed

- A classic Windows XP-style look replaces the slate look: a beige window,
  Courier New typewriter font throughout, sunken fields, XP-style buttons
  and tabs, and a white graph with a light grey grid. The editor, results
  and Math Tools pages match.
- The toolbar icons for Math Keyboard, Show Steps, History, Math Tools,
  Examples and Help are now drawn in colour.

### Removed

- The dark theme and the View → Theme menu.
- Simplified Chinese interface and the View → Language menu; the app is English only.

## [7.8] - 2026-12-11

### Added

- A menu bar with File (Reset, Save Graph, Quit), View (Show Steps, History,
  Math Keyboard, Theme, Language), Tools (Math Tools, Examples) and Help (Usage
  Instructions, About).
- An About box that shows the version.
- Shortcuts: Ctrl+Return (⌘↩ on macOS) calculates; Ctrl+K opens the math
  keyboard, Ctrl+Shift+H the history and Ctrl+S saves the graph.

### Changed

- The app has a more standard look: Qt's Fusion style with one style sheet in
  the colours of CircuitCanvas, rounded inputs and buttons, and Calculate as the
  one blue main button. The dark theme has the same shapes.
- The toolbar shows icons with labels for Math Keyboard, Show Steps, History,
  Math Tools, Examples and Help; the Language and Theme boxes moved to the View
  menu.
- The editor and results pages use the same colours as the rest of the app.

## [7.7] - 2026-12-07

### Added

- `pyproject.toml` with the project's details and tool settings.
- CONTRIBUTING.md, issue templates for bugs and feature requests, and a pull
  request template.
- Badges at the top of the README for the tests, the Windows build, the latest
  release, Python, code style and license.

### Changed

- The project's code is formatted and linted with ruff, and CI checks both on
  every pull request.

## [7.6] - 2026-12-03

### Added

- Both desktop apps include the license texts: the project's MIT license and
  the licenses of MathLive, NumPy and Solving, in a `LICENSES` folder inside
  the app.

### Changed

- The vendored libraries' licenses moved from `python/THIRD_PARTY_NOTICES` to
  a top-level `LICENSES` folder next to `LICENSE`.
- The app builds take the license files from git when a local checkout hides
  them.
- Changes now reach `main` through pull requests with the tests as a check.

## [7.5] - 2026-12-03

### Fixed

- The Windows build works again. From 7.0-beta to 7.4 its tests stopped at the
  first test file that loaded matplotlib before the calculator's own NumPy
  setup, so Windows picked up the bundled macOS-only NumPy and no Windows app
  was made. The test runner now sets NumPy up before loading any test.
- History rows follow the language setting. Switching to 中文 used to leave
  earlier rows in English.
- An open Math Tools window follows language and theme changes.
- When the area animation cannot start, the graph says so instead of the button
  just flicking back.
- After a result without steps (such as a divergent integral), the steps under
  the graph say that steps are not available, instead of "Calculate an
  integral, and its steps appear here."

### Changed

- Math Tools builds each tool's page the first time it is opened, so opening the
  window creates one math editor instead of five (about 155 ms instead of 360 ms).
- When the steps of a result arrive, only the steps under the graph are
  redrawn; the result values above are no longer sent again.
- After the animation, quick mouse moves over the graph are drawn at most about
  30 times a second, which keeps the line smooth on slower computers.
- The front page names the current version, and a test keeps it in step with
  `VERSION`. The Windows download is the v7.5 build.

## [7.4] - 2026-12-03

### Fixed

- An integral with an infinite limit (for example `sin(x)/x` from −∞ to ∞)
  now draws its graph instead of leaving it empty. The graph shows the part of
  the curve where the function still matters, reaching out from the finite
  limit (or from 0) until the function has faded, with the area shaded and
  `−∞ ←` / `→ ∞` under the axis to show that it goes on. Show Animation stays
  hidden for these integrals, because the sweep needs a finite end.
- A hole the curve passes through, such as `sin(x)/x` at 0, no longer breaks
  the line or the shading. A real break, as in `1/x` or `1/x^2` at 0, still does.

### Changed

- The macOS app on the main page is now the v7.4 build.

## [7.3] - 2026-12-03

### Changed

- The **Integration Steps** section of the results (and everything below it)
  now sits under the graph, in place of the plain-text steps panel from 7.2.
  The results above it (exact result, integral result and total time) stay
  where they were.
- The **Show Steps** button is back in the toolbar, next to History.
- The left side has no blank band any more. The calculator takes only the
  height its fields and buttons need, the results sit right under the buttons
  and fit their content, and spare height goes below them. The editor box also
  fits its fields.
- In a narrow window the results show one row per value (label, then value),
  so long values are not cut off; a wide window keeps three columns. A missing
  time is shown as a small note instead of being cut off in large type.

## [7.2] - 2026-12-03

### Changed

- The steps of the latest result now appear by themselves under the graph, in
  an **Integral Steps** panel with a Copy button, where the history list used
  to be. They are worked out in the background and follow the language setting.
  The Show Steps button is gone.
- History moved to a **History** button in the toolbar. It opens a window with
  the earlier calculations: click a row to fill in the calculator, or
  double-click it to calculate it again.

### Fixed

- Typing `inf` in a field now gives the infinity sign ∞ (and `-inf` gives −∞).
  Before, the editor turned `in` into the "element of" sign, so `inf` showed
  as "∈ f" and could not be calculated.

## [7.1] - 2026-12-03

The program is the same as 7.0; only the download changed.

### Changed

- The macOS app on the main page is now the v7.0 build (Apple silicon), with
  Show Animation, the speed slider and the line the mouse moves. It is attached
  to the [v7.0 release](https://github.com/lpts1011/Integral-Calculator/releases/tag/v7.0).
  The Windows app is still v6.1.

## [7.0] - 2026-12-03 — Visual Edition

The formal release of everything in 7.0-beta, with one addition.

### Added

- A **Speed** slider beside Show Animation sets how fast the line sweeps, from
  0.2× (about 25 seconds) to 10× (about half a second). Moving it during an
  animation changes the speed at once.

## [7.0-beta] - 2026-12-03 — Visual Edition

### Added

- An area animation for people who have not met integrals. After a definite
  integral is calculated and its graph is drawn, a **Show Animation** button
  appears below Calculate. A line then sweeps across the graph from the lower
  limit to the upper limit. Behind it the area between the curve and the x-axis
  fills in: green where it is added and red where it is subtracted. A running
  total counts up to the integral's value, and a hint says why each piece is
  added or subtracted. The button becomes Stop while the animation plays and
  Replay when it ends. Stopping it, or calculating again, brings back the usual
  graph. Reversed limits sweep right to left and keep the sign of the result.
- When the animation ends, the line follows the mouse. The area fills in up to
  the line, and the total shows the area from the lower limit to it. Moving the
  mouse off the graph shows the integral's value again. With the graph's pan or
  zoom tool on, dragging still moves the graph.

## [6.3] - 2026-12-03 — Integrated Edition

### Fixed

- Divergent integrals with a steep pole are reported as divergent.
  √(1 + 1/x⁶) and √(1 + 1/x⁸) on [0, 1] were shown as the exact values ≈ 0.9088
  and ≈ 0.9350. Close to such a pole the numerical engine gives up before the
  smallest test interval, and that failure used to cancel the whole check; the
  check now judges the growth from the intervals before the failure.
- A decimal exponent no longer stops the symbolic engine with an internal error.
  1/(1 − x²)^0.5 showed "expr not of form a*x**b"; it now gives π/2 on [0, 1]
  and asin(x) as an antiderivative, like ^(1/2). Any other internal error of the
  symbolic engine now hands the integral to the numerical engine.

## [6.2] - 2026-12-03 — Integrated Edition

### Added

- Math Tools has a new tool, **Area Between Curves**. It finds where y = f(x) and
  y = g(x) cross, splits the interval there, and adds ∫ (upper − lower) dx over
  each piece, so x³ and x on [−1, 1] give 1/2 instead of 0. With no limits it
  uses the outermost points where the curves meet (x + 2 and x² give 9/2), for
  any function except periodic ones. Meeting points are shown exactly when
  possible (π/4, 5π/4), and the exact area is checked against the numerical one.
- `sec`, `csc`, `cot`, `sech`, `csch`, `coth`, `asec`, `acsc`, `acot` and `acoth`
  can be used in functions, and `arcsin`, `arccos` and `arctan` are accepted as
  other names for `asin`, `acos` and `atan`.
- `gamma`, `erf` and `erfc` can be used in functions, and `oo` and `∞` as limits.
- Input typed or pasted with a Chinese keyboard or from documents is understood:
  full-width characters (，（）＝), − × ÷ π ∞, superscript powers such as x², and
  absolute values written |x|, including sin|x| and 2|x|.

### Changed

- An exact result is reused whatever time limit or cancel button it was first
  computed with, so Show Steps and Compare Methods no longer repeat the symbolic
  work for an integral the calculator has just solved.
- The result panel and Show Steps share one antiderivative instead of each
  integrating again.
- The background worker loads the numerical engine at start, so the first
  numerical fallback is not delayed.
- Romberg no longer runs its extra Gaussian check for a recognized oscillation,
  where the check's result was not used.
- Show Steps builds its text in the background, so the window no longer stops
  responding while the symbolic steps are worked out.
- The trapezoidal and Simpson rules reuse their samples for the error estimate
  (2001 function evaluations instead of 3002 by default), and adaptive Simpson
  evaluates the shared ends of its starting panels once.
- The symbolic worker keeps running after an ordinary calculation error; it is
  restarted only after a timeout or cancel, saving about half a second.
- The window applies its theme once at start, and the history keeps the latest
  500 calculations.

### Fixed

- Exact definite results are checked against the numerical engine. The symbolic
  engine returns a wrong closed form for some integrands, mostly |f|, sign, Min
  and Max of a periodic function over more than one period: ∫₀¹⁰ |sin x| dx was
  shown as cos(10) + 3 ≈ 2.16, and is ≈ 6.160928474. An exact result is replaced
  by the checked number only when two different numerical rules agree with each
  other and disagree with it. Polar area, arc length and volume in Math Tools
  use the same check; the y-axis volume of sin(x) on [0, 10] was −9.82 and is
  ≈ 187.57.
- The check also covers functions that jump across a point where the symbolic
  engine sees a pole, such as atan(tan x) at π/2. ∫₀⁴ atan(tan x) dx was shown as
  8 − 4π ≈ −4.57, and is ≈ 0.3684315862.
- A definite integral that diverges, such as 1/x on [0, 1] or [−1, 1], is
  reported as divergent. It was shown as the exact value `oo` or `nan`.
- A divergent integral the symbolic engine gives a finite value for is reported
  as divergent. √(1 + 1/x⁴) on [0, 1] was shown as the exact value ≈ 0.847, and
  so was the arc length of 1/x on [0, 1]. When the numerical check cannot
  finish, the calculator now checks whether the integral keeps growing toward
  the limits.
- An integral that oscillates without settling, such as sin x on (−∞, ∞) or
  cos x on [0, ∞), is reported as divergent. It was shown as the exact value
  ⟨−2, 2⟩ or ⟨−1, 1⟩.
- The Math Keyboard keys asin, acos, atan, asinh, acosh, atanh, sign, Min, Max
  and ⁿ√x now give input the calculator accepts. The editor returns these names
  letter by letter ("a s i n (x)") and roots as `root(n)(x)`, which was rejected.
  A refilled function such as asin(x) also stays valid after it is edited.
- An unknown variable or function gets a clear message ("Only variable x is
  allowed", "Missing parameter values for: a", "Unknown function: floor"). Every
  such input used to show "name 'Symbol' is not defined".
- Arc length works for functions with |f| or sign, such as |sin x|. The tool used
  to stop with a printing error. Arc length without a closed form now uses the
  checked numerical engine.
- The limit shown in the steps of an improper integral follows the end and sign
  of the infinite limit; reversed limits such as ∫ from 1 to −∞ were written with
  b → ∞.
- Text results keep function names that contain "pi": `expint` was printed as
  `exπnt`.
- A division by zero or an overflow at a single sample point gives the usual
  "non-finite values" message instead of a raw Python error.
- Volume of revolution about the y-axis is never negative. It turns the region
  between the curve and the x-axis, so rotating y = −x on [0, 1] gives 2π/3
  instead of −2π/3.
- When the limits cross the y-axis, both sides sweep the same shells. Each shell
  is now counted once, so x² on [−1, 1] gives π/2 instead of 0. The result
  explains this in a note.
- Volume without a closed form uses the checked numerical engine.
- Cancelling a calculation closes it quietly. It used to open an error box
  saying "Calculation cancelled."
- Error messages, suggestions and Show Steps follow the chosen language. They
  were always in English.
- Math Tools errors get the same explanations and suggestions as the calculator.
- Show Steps no longer shows F(b) − F(a) when the antiderivative found jumps inside
  the interval and the difference is not the integral.
- The Area tool shows 0 where positive and negative parts cancel. sin(x) on
  [0, 2π] showed a signed integral of 2.22e-16.
- A limit such as 1/0 or √−1 gets the message "Enter a real number, inf or
  -inf" instead of a Python TypeError.

## [6.1] - 2026-11-04 — Integrated Edition

### Changed

- Math Tools results are typeset as formulas, like the main result panel, with
  fractions written one above the other. One result area below the tools shows the
  open tool's latest result.
- Substitution uses the positive branch, so u = x² gives x(u) = √u.

### Fixed

- Numerical fallback and Math Tools area calculations now use the checked finite
  numerical engine, retaining narrow-peak detection, piecewise splits and support
  for integrable endpoint singularities.
- Numerical fallback observes cancellation; improper fallback also has evaluation
  and time budgets. A divergent endpoint such as ∫₀¹ 1/x dx now gives the same
  plain "the integral may diverge" message as a divergent infinite limit.
- Reversing limits preserves geometric areas, arc lengths and disk volumes, while
  the signed integral still changes sign (and a zero result shows 0, not -0).
- Arc length without a closed form said "no closed form" in English in every
  language; it now explains in the chosen language that the numerical value is
  shown below.

## [6.0] - 2026-11-03 — Integrated Edition

### Changed

- One calculator screen replaces the Basic, Advanced, and Improper tabs. **Auto**
  gives the exact answer when one exists (including infinite limits and divergence)
  and a number otherwise; **More options** holds the numerical method and
  **Compare Methods**.
- The result panel is the single place results appear; it now also says when an
  improper integral diverges. Progress and **Cancel** appear only while a
  calculation runs.
- Math Tools is one list of four tools: Area, Polar Area, Arc Length & Volume, and
  Integration Techniques. Editors grow to fit their fields.
- The interface is complete in English and Simplified Chinese, including Math
  Tools, graph labels, history entries, and the theme menu. Graphs use a Chinese
  font when one is installed.

### Fixed

- Switching the language or theme, or panning the graph, no longer closes the app
  on recent macOS versions (Qt crashed while drawing the busy and move cursors).
- Exact results are simplified, so ∫ sin(x²) dx is √2·√π·S(√2·x/√π)/2 instead of
  a long expression with gamma functions, and results that use special functions
  are shown as typeset formulas instead of plain text.
- When an exact value needs special functions or is long, **Auto** shows the
  numerical value instead. When no exact form is found in time, including for
  infinite limits, **Auto** gives the numerical value instead of an error.
- History entries no longer show "= ≈" before approximate values.

### Removed

- Tolerance, budget, Gaussian-order, seed, step-size, and split-point inputs; the
  numerical engine keeps its defaults and automatic breakpoints.
- Method recommendations and the "Apply Recommendation" button (Auto already
  chooses), the "View Exact Result" pop-up, and the duplicate result line.
- Math Tools pages that repeated other features or went beyond single integrals:
  Average Value, Convergence Table, Convergence, Error Plot, Analysis, Sensitivity,
  Double Integral, Multiple Integrals, Taylor Series, Fourier/Laplace/ODE, Verify
  Antiderivative, Parameter Slider, and Piecewise Builder.
- The Signal Integration workspace (CSV import, noise/drift, convolution, Fourier
  reconstruction) and its example data.
- Traditional Chinese, Japanese, Korean, Spanish, French, Arabic, and Hindi, which
  were only partly translated.

## [5.1] - 2026-11-03 — Detailed Edition

### Changed

- Faster numerical integration: cached oscillation and narrow-peak analysis per
  expression, a direct scalar path for adaptive quadrature nodes, one NumPy
  error-state context per integration, and cached engine attribute lookups.
  A mixed 110-integration workload runs about 4.7× faster and method comparison
  about 2.3× faster, with bit-identical results.
- Faster graph rendering: vectorized zero-crossing search, area shading without
  per-region interpolation, and fixed legend placement for dense plots. Plots of
  high-frequency functions render about 5× faster; ordinary plots are unchanged.
- Faster start: SciPy loads where it is used, and the symbolic worker warms up in
  the background after the window opens, so the first exact answer takes about
  57 ms instead of 370 ms.
- Version numbers, Git tags, release titles, and download file names now use
  two-part names (`v5.0`, `v4.1`, `v3.1-beta`, …).

### Removed

- The C++ edition (`cpp/`) and its CI job; the project is now Python-only.
- The standalone single-file launcher generator (`build_standalone.py`) and its
  payload-parity test.
- Unused numerical helpers (`composite_simpson_38`, `romberg_custom`,
  `monte_carlo_stratified`), an unused plotting helper, a duplicate plot-theme
  function, an obsolete symbolic worker, unused attributes, and unused imports.

## [5.0] - 2026-10-08 — Detailed Edition

### Added

- Python signal workspace: CSV samples, cumulative integration, mean/RMS/energy,
  noise/bias drift experiments, direct versus FFT convolution, and Fourier reconstruction.
- Auto selection, adaptive Gauss–Kronrod and weighted oscillatory integration;
  error tolerances, calculation budgets, cancellation, and evaluation diagnostics.
- Reproducible integration benchmarks, analytic-reference fixtures, sample CSV,
  and engineering workflow documentation.
- Reusable isolated worker with timeout/cancellation recovery and large-result transport.
- Root Windows CI/build workflow and portable installed-NumPy fallback.

### Fixed

- Infinite enumeration of periodic singularity sets and blocking recommendations.
- False Romberg convergence for aliased high-frequency grids and missed quadratic
  exponential narrow peaks.
- Rejected integrable endpoint singularities, false plotted zeros at poles,
  and unbounded allocations from tiny steps.
- Convergence tables whose displayed sample count did not control the algorithm.
- Deterministic segment error aggregation, independent Monte Carlo segment seeds,
  and global tolerance checks.
- Piecewise boundary values in closed-node rules and ambiguous comparison accuracy.

### Changed

- Moved mathematical tools to cancellable background jobs; reused compiled
  functions, quadrature nodes, parsed parameter expressions, and symbolic work.
- Synchronized existing offline MathLive/Qt interface and packaging improvements;
  removed retired Tkinter production modules.
- Rebuilt Python macOS app and standalone bundle as v5.0. C++ algorithms remain
  unchanged; new Python features are documented as not yet ported.

## [4.0] - 2026-07-13

### Added

- Introduced a native C++20 and Qt 6 edition alongside the Python reference edition.
- Added a native real-time integral preview and Python-style basic integration layout to C++.
- Added eight numerical integration methods, infinite-interval transformations, split intervals, plotting, history, themes, export, and background calculations to C++.
- Added native C++ mathematical tools for Taylor and Fourier approximations, Laplace transforms, first-order ODEs, convergence and error analysis, geometry, multiple integrals, sensitivity, and antiderivative verification.
- Added C++ favorites, templates, recommendations, history refill, suggestions, usage instructions, Markdown/LaTeX export, and nine language selectors.
- Added C++ core and preview-update tests.

### Changed

- Reorganized the repository into `python/` and `cpp/` source directories.
- Replaced historical nonstandard tags with the `vMAJOR.MINOR.PATCH` convention.
- Moved generated applications and standalone bundles out of Git history and into Release assets.
- Rewrote the README for the dual-language project and documented C++ parity limitations.

### Verified

- Python: 45 tests passed.
- Python standalone bundle: self-test passed.
- C++: core and live-preview tests passed.
- C++ macOS Release application: packaged and visually verified.

## Historical Releases

### 3.2 - 2026-06-07

- Localized the project-owned symbolic and numerical runtimes.
- Added parsing and numerical caches, removed unused vendored modules, and rebuilt the macOS bundle.

### 3.1 - 2026-06-02

- Added the first macOS `.app` distribution and expanded Math Tools.

### 2.9 - 2026-06-01

- Added parameters, split-point integration, method comparison, improved plotting, and Markdown/LaTeX export.

### 2.0-2.8 - 2026-01-31 to 2026-05-31

- Developed multilingual support, numerical methods, exact-result handling, history interaction, live preview, error estimates, recommendations, favorites, themes, testing, and the modular Python architecture.
