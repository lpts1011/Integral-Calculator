"""Budgeted numerical quadrature with explicit convergence diagnostics.

Error estimates are numerical diagnostics, not certified bounds. Structural
breakpoints reduce missed-feature and aliasing failures for supported inputs.
"""

from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise

import calengine as np

# SciPy is imported where it is used; it is a large share of application startup.


class CalculationCancelled(ValueError):
    pass


class FriCASNotLoaded(BaseException):
    """Only in the browser, where FriCAS is loaded when it is first needed.

    Not an Exception, so that no stage takes it for an integral without an answer.
    ``again`` is for the second call: what need not be tried once more."""

    again: dict | None = None


def check_cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise CalculationCancelled("Calculation cancelled.")


class NumericalConvergenceError(ValueError):
    pass


@dataclass(frozen=True)
class NumericalOptions:
    epsabs: float = 1e-8
    epsrel: float = 1e-8
    max_evaluations: int = 200000
    max_seconds: float = 8.0
    intervals: int | None = None
    order: int = 64
    max_level: int = 16
    seed: int = 0
    repeats: int = 3
    cancel: object = None

    def validated(self):
        if not (math.isfinite(self.epsabs) and math.isfinite(self.epsrel)):
            raise ValueError("Error tolerances must be finite.")
        if self.epsabs <= 0 or self.epsrel <= 0:
            raise ValueError("Absolute and relative error tolerances must be positive.")
        if not math.isfinite(self.max_seconds) or self.max_seconds <= 0:
            raise ValueError("Time budget must be finite and positive.")
        if not 32 <= self.max_evaluations <= 2000000:
            raise ValueError("Evaluation budget must be between 32 and 2000000.")
        if not 2 <= self.order <= 1024 or not 2 <= self.max_level <= 20:
            raise ValueError("Invalid Gaussian order or Romberg level.")
        if self.intervals is not None and not 1 <= self.intervals <= self.max_evaluations:
            raise ValueError("Interval count exceeds the evaluation budget.")
        return self


# Panels (Monte Carlo: samples) of one piece when no step size is given.
DEFAULT_COUNTS = {
    "Rectangle": 1000,
    "Trapezoidal": 2000,
    "Simpson": 2000,
    "Simpson 3/8": 300,
    "Monte Carlo": 8000,
}


def default_count(method, pieces=1, limit=200000):
    """The default panels of each piece, fewer where many pieces share the evaluation budget."""
    # A piece can need two samples per panel, the error estimate included.
    share = int(limit * 0.45 / pieces)
    return min(DEFAULT_COUNTS[method], max(12, share - share % 6))


def get_options(options=None):
    return (
        options if isinstance(options, NumericalOptions) else NumericalOptions(**(options or {}))
    ).validated()


class EvaluationBudget:
    def __init__(self, function, options):
        self.function, self.options = function, options
        self.started = time.perf_counter()
        self.count = 0
        self.expression = getattr(function, "expression", None)

    def check(self):
        check_cancelled(self.options.cancel)
        if time.perf_counter() - self.started > self.options.max_seconds:
            raise NumericalConvergenceError("Time budget exceeded; convergence was not confirmed.")

    def _spend(self, count):
        self.check()
        self.count += count
        if self.count > self.options.max_evaluations:
            raise NumericalConvergenceError(
                "Evaluation budget exceeded; increase the budget or split the interval."
            )

    def __call__(self, values):
        self._spend(int(np.asarray(values).size))
        output = np.asarray(self.function(values), dtype=float)
        if not np.all(np.isfinite(output)):
            raise ValueError("Function produced non-finite values at quadrature nodes.")
        return output

    def scalar(self, value):
        # Adaptive quadrature calls this once per node, so avoid array round trips.
        self._spend(1)
        try:
            output = self.function(value)
        except (ZeroDivisionError, OverflowError):
            # Plain floats raise where arrays would return inf or nan.
            raise ValueError("Function produced non-finite values at quadrature nodes.") from None
        result = (
            output
            if isinstance(output, float)
            else float(np.asarray(output, dtype=float).reshape(-1)[0])
        )
        if not math.isfinite(result):
            raise ValueError("Function produced non-finite values at quadrature nodes.")
        return float(result)


def oscillatory_factor(expr):
    """Recognize one linear-phase sine/cosine factor without guessing frequency."""
    if expr is None:
        return None
    return _oscillatory_factor_cached(expr)


@lru_cache(maxsize=256)
def _oscillatory_factor_cached(expr):
    from parser_utils import x_sym

    from solving import cos, sin

    atoms = expr.atoms(sin, cos)
    if len(atoms) != 1:
        return None
    trig = next(iter(atoms))
    frequency = trig.args[0].diff(x_sym)
    phase = trig.args[0].subs(x_sym, 0)
    if frequency.has(x_sym) or phase.has(x_sym):
        return None
    # Dividing out a product factor preserves exp(-k*(x-c)^2). Polynomial
    # cancellation can expand it into a product of overflowing exponentials.
    amplitude = expr / trig
    if amplitude.has(sin, cos):
        return None
    try:
        w, phi = float(frequency), float(phase)
        if math.isfinite(w) and math.isfinite(phi) and w:
            return amplitude, "sin" if trig.func == sin else "cos", w, phi
    except (TypeError, ValueError):
        pass
    return None


def fastest_wave(expr) -> float:
    """The highest frequency in a formula of waves: 128*pi for sin(64*pi*x)^2, whose squares
    turn twice as fast. 0 when there is none that can be read."""
    if expr is None:
        return 0.0
    return _fastest_wave_cached(expr)


@lru_cache(maxsize=256)
def _fastest_wave_cached(expr):
    from parser_utils import x_sym

    from solving import Pow, cos, sin

    total = 0.0
    for wave in expr.atoms(sin, cos):
        rate = wave.args[0].diff(x_sym)
        if not rate.is_number or not rate.is_real:
            continue
        powers = [p.exp for p in expr.atoms(Pow) if p.base == wave and p.exp.is_number]
        most = max((abs(float(p)) for p in powers if p.is_real), default=1.0)
        total += abs(float(rate)) * max(1.0, most)
    return total


def structural_points(expr, a, b):
    """Where narrow peaks and steps need divisions of their own (landmarks)."""
    if expr is None:
        return []
    return list(_structural_points_cached(expr, float(a), float(b)))


@lru_cache(maxsize=512)
def _structural_points_cached(expr, a, b):
    from landmarks import divisions

    try:
        return tuple(divisions(expr, a, b))
    except (ValueError, TypeError, ArithmeticError):
        return ()


def _quad_checked(f, a, b, options, **kwargs):
    from scipy.integrate import quad

    output = quad(
        f,
        a,
        b,
        epsabs=options.epsabs,
        epsrel=options.epsrel,
        limit=min(1000, max(50, options.max_evaluations // 42)),
        full_output=1,
        **kwargs,
    )
    if len(output) > 3:
        raise NumericalConvergenceError(str(output[3]))
    value, error = float(output[0]), float(output[1])
    if not math.isfinite(value) or not math.isfinite(error):
        raise NumericalConvergenceError("Quadrature did not return a finite estimate.")
    if error > max(options.epsabs, options.epsrel * abs(value)):
        raise NumericalConvergenceError("Requested accuracy was not reached.")
    return value, error


def _starts_far_out(left, right) -> bool:
    return (right == math.inf and left > 10) or (left == -math.inf and right < -10)


def _far_piece(budget, left, right, options):
    """From a point far out to infinity, on the scale of that point: x = start/u."""
    start = left if right == math.inf else right

    def function(u):
        return budget.scalar(start / u) * abs(start) / (u * u)

    return _quad_checked(function, 0.0, 1.0, options)


def quad_with_breakpoints(budget, a, b, points, **weights):
    """Split explicitly where SciPy cannot accept points (weights or infinity).

    All pieces share one time and evaluation budget. Allocate the absolute
    tolerance across pieces and check it again after signed cancellation.
    """
    budget.check()
    lo, hi = sorted((a, b))
    opts = budget.options
    if not points:
        return _quad_checked(budget.scalar, a, b, opts, **weights)
    panel_opts = replace(opts, epsabs=opts.epsabs / (len(points) + 1))
    values, errors = [], []
    for left, right in pairwise([lo, *points, hi]):
        if not weights and _starts_far_out(left, right):
            value, error = _far_piece(budget, left, right, panel_opts)
        else:
            value, error = _quad_checked(budget.scalar, left, right, panel_opts, **weights)
        values.append(value)
        errors.append(error)
    total, error = math.fsum(values), math.fsum(errors)
    if error > max(opts.epsabs, opts.epsrel * abs(total)):
        raise NumericalConvergenceError("Requested accuracy was not reached.")
    return (total if a <= b else -total), error


def _weighted_quad(budget, a, b, factor, points):
    from numeric_methods import build_numeric_callable

    amplitude, kind, w, phase = factor
    raw = build_numeric_callable(amplitude)
    original = budget.function
    budget.function = raw
    try:
        components = [(math.cos(phase), kind)]
        if phase:
            components.append(
                (math.sin(phase) * (1 if kind == "sin" else -1), "cos" if kind == "sin" else "sin")
            )
        result, error = 0.0, 0.0
        for coefficient, weight in components:
            value, estimate = quad_with_breakpoints(budget, a, b, points, weight=weight, wvar=w)
            result += coefficient * value
            error += abs(coefficient) * estimate
        return result, error
    finally:
        budget.function = original


def _adaptive_simpson(f, a, b, options):
    """Globally refine the interval with the largest Richardson error."""
    serial = 0

    def panel(left, right, fl, fm, fr):
        nonlocal serial
        mid = (left + right) / 2
        f1, f3 = f.scalar((left + mid) / 2), f.scalar((mid + right) / 2)
        coarse = (right - left) * (fl + 4 * fm + fr) / 6
        fine = (right - left) * (fl + 4 * f1 + 2 * fm + 4 * f3 + fr) / 12
        error = abs(fine - coarse) / 15
        serial += 1
        return (-error, serial, left, right, fl, f1, fm, f3, fr, fine + (fine - coarse) / 15)

    waves = fastest_wave(f.expression) * (b - a) / (2 * math.pi)
    initial = max(16, math.ceil(waves * 8))
    if initial * 5 > options.max_evaluations:
        raise NumericalConvergenceError(
            "Oscillation requires more samples than the evaluation budget."
        )
    nodes = sorted(
        set(np.linspace(a, b, initial + 1).tolist() + structural_points(f.expression, a, b))
    )
    heap, total, error = [], 0.0, 0.0
    # Neighbouring panels share an end, so each end is evaluated once.
    ends = [f.scalar(node) for node in nodes]
    for left, right, fl, fr in zip(nodes[:-1], nodes[1:], ends[:-1], ends[1:], strict=True):
        item = panel(left, right, fl, f.scalar((left + right) / 2), fr)
        heapq.heappush(heap, item)
        total += item[-1]
        error -= item[0]
    while error > max(options.epsabs, options.epsrel * abs(total)):
        f.check()
        item = heapq.heappop(heap)
        neg, _, left, right, fl, f1, fm, f3, fr, value = item
        mid = (left + right) / 2
        if mid in (left, right):
            raise NumericalConvergenceError("Roundoff prevents further interval refinement.")
        total -= value
        error += neg
        for child in (panel(left, mid, fl, f1, fm), panel(mid, right, fm, f3, fr)):
            heapq.heappush(heap, child)
            total += child[-1]
            error -= child[0]
    if waves > 4:
        # A grid that a wave fits into sees one phase of it only. Other points see others.
        from numeric_methods import gaussian_quadrature_fixed

        order = min(1024, math.ceil(waves * 6) + 17)
        check = gaussian_quadrature_fixed(f, a, b, order)
        room = 1e-5 * max(abs(check), abs(total)) + 100 * options.epsabs
        if waves * 6 <= 1024 and abs(check - total) > room:
            raise NumericalConvergenceError("Two sets of samples disagree about this wave.")
    return total, max(0.0, error)


def _romberg(f, a, b, options):
    factor = oscillatory_factor(f.expression)
    minimum_level = (
        max(5, math.ceil(math.log2(max(1.0, abs(factor[2] * (b - a)) / (2 * math.pi) * 8))))
        if factor
        else 5
    )
    previous = [0.5 * (b - a) * (f.scalar(a) + f.scalar(b))]
    for level in range(1, options.max_level + 1):
        n = 2**level
        h = (b - a) / n
        if f.count + n // 2 > options.max_evaluations:
            raise NumericalConvergenceError("Romberg exceeded its evaluation budget.")
        values = f(a + h * np.arange(1, n, 2))
        current = [0.5 * previous[0] + h * float(np.sum(values))]
        for order in range(1, level + 1):
            current.append(current[-1] + (current[-1] - previous[order - 1]) / (4**order - 1))
        error = abs(current[-1] - previous[-1])
        if level >= minimum_level and error <= max(
            options.epsabs, options.epsrel * abs(current[-1])
        ):
            # An independent non-dyadic quadrature catches false grid agreement.
            # A recognized oscillation already set the minimum level instead.
            if not factor:
                from numeric_methods import gaussian_quadrature_fixed

                check = gaussian_quadrature_fixed(f, a, b, min(128, max(17, n // 2 + 1)))
                if abs(check - current[-1]) > max(
                    options.epsabs * 10, options.epsrel * abs(current[-1]) * 10
                ):
                    previous = current
                    continue
            return current[-1], error
        previous = current
    raise NumericalConvergenceError("Romberg did not reach the requested accuracy.")


def _fixed_size(method, n):
    if method == "Simpson" and n % 2:
        n += 1
    if method == "Simpson 3/8":
        n += (-n) % 3
    return n


def _fixed_rule(method, nodes, values, a, b, n):
    if method == "Trapezoidal":
        return float(np.trapezoid(values, nodes))
    if method == "Simpson":
        from scipy.integrate import simpson

        return float(simpson(values, x=nodes))
    return float(
        3
        * (b - a)
        / n
        / 8
        * (values[0] + values[-1] + 3 * np.sum(values[1:-1]) - np.sum(values[3:n:3]))
    )


def _fixed(f, method, a, b, n):
    n = _fixed_size(method, n)
    if n + 1 > f.options.max_evaluations - f.count:
        raise NumericalConvergenceError("Sample count exceeds the evaluation budget.")
    nodes = np.linspace(a, b, n + 1)
    if method == "Rectangle":
        value = float(np.sum(f((nodes[:-1] + nodes[1:]) / 2))) * (b - a) / n
    else:
        values = f(nodes)
        value = _fixed_rule(method, nodes, values, a, b, n)
    return value, n


def _fixed_with_coarse(f, method, a, b, n):
    """The rule with n panels and with half as many, for the error estimate.

    When every coarse node is also a fine node (an even panel count that the
    rule accepts when halved), the coarse rule reuses the fine samples instead
    of evaluating the function again: 2001 samples instead of 3002 for the
    default trapezoidal rule.
    """
    n = _fixed_size(method, n)
    half = _fixed_size(method, max(1, n // 2))
    if method == "Rectangle" or half * 2 != n:
        value, n = _fixed(f, method, a, b, n)
        return value, n, _fixed(f, method, a, b, half)[0]
    if n + 1 > f.options.max_evaluations - f.count:
        raise NumericalConvergenceError("Sample count exceeds the evaluation budget.")
    nodes = np.linspace(a, b, n + 1)
    values = f(nodes)
    value = _fixed_rule(method, nodes, values, a, b, n)
    coarse = _fixed_rule(method, nodes[::2], values[::2], a, b, half)
    return value, n, coarse


def _independent_difference(f, method, a, b, n, value, points):
    """How far a fixed rule's value is from one that shares no nodes with it; 0 if unavailable.

    The rule with n and with n/2 panels can agree and both be wrong: every
    node of sin(100x)^2 on [0, pi] falls on the same few phases, and the nodes
    all miss a narrow peak. The check uses a panel count without a common
    pattern, or the adaptive rule where the formula has a known narrow peak.
    """
    room = f.options.max_evaluations - f.count
    try:
        if points:
            return abs(_quad_checked(f.scalar, a, b, f.options, points=points)[0] - value)
        unit = {"Simpson": 2, "Simpson 3/8": 3}.get(method, 1)
        panels = n // 2 // unit
        while panels > 1 and math.gcd(panels, n) != 1:
            panels -= 1
        if panels < 2 or panels * unit + 1 > room:
            return 0.0
        ratio = (n / (panels * unit)) ** (4 if unit > 1 else 2)
        return abs(_fixed(f, method, a, b, panels * unit)[0] - value) / (ratio - 1)
    except NumericalConvergenceError:
        return 0.0


def integrate_numerically(
    method, function, a, b, delta=None, *, progress_callback=None, options=None
):
    opts = get_options(options)
    if not (math.isfinite(a) and math.isfinite(b)):
        raise ValueError(
            "Numerical integration requires finite limits; use the improper-integral workflow."
        )
    if delta is not None and (not math.isfinite(delta) or delta <= 0):
        raise ValueError("Step size must be finite and positive.")
    sign = 1 if b >= a else -1
    a, b = sorted((float(a), float(b)))
    f = EvaluationBudget(function, opts)
    requested = method
    reason = "Selected by user"
    parameter = None
    factor = oscillatory_factor(f.expression)
    points = structural_points(f.expression, a, b)
    if method == "Auto":
        if factor and abs(factor[2] * (b - a)) > 20:
            method = "Oscillatory Quadrature"
            reason = "Recognized a linear-phase oscillation"
        else:
            method = "Adaptive Gauss-Kronrod"
            reason = "Adaptive error control with structural breakpoints"
    # Invalid points are rejected after evaluation; suppress NumPy warnings once.
    with np.errstate(all="ignore"):
        if a == b:
            value, error = 0.0, 0.0
        elif method in {"Adaptive Gauss-Kronrod", "Adaptive Simpson"}:
            if method == "Adaptive Simpson":
                value, error = _adaptive_simpson(f, a, b, opts)
            else:
                value, error = _quad_checked(
                    f.scalar, a, b, opts, **({"points": points} if points else {})
                )
        elif method == "Oscillatory Quadrature":
            if not factor:
                raise ValueError(
                    "Oscillatory Quadrature requires a recognizable linear-phase sine or cosine factor."
                )
            value, error = _weighted_quad(f, a, b, factor, points)
            parameter = {"angular_frequency": factor[2]}
        elif method == "Romberg":
            # Each side of a narrow peak on its own, so that the grid cannot miss it.
            ends = [a, *points, b]
            part = replace(opts, epsabs=opts.epsabs / (len(ends) - 1))
            pieces = [_romberg(f, left, right, part) for left, right in pairwise(ends)]
            value = math.fsum(piece[0] for piece in pieces)
            error = math.fsum(piece[1] for piece in pieces)
            parameter = {"max_level": opts.max_level}
        elif method == "Gaussian Quadrature":
            from numeric_methods import gaussian_quadrature_fixed

            bounds = [a, *points, b]
            value, error = 0.0, 0.0
            for left, right in pairwise(bounds):
                fine = gaussian_quadrature_fixed(f, left, right, opts.order)
                coarse = gaussian_quadrature_fixed(f, left, right, max(2, opts.order // 2))
                value += fine
                error += abs(fine - coarse)
            parameter = {"order": opts.order}
        elif method == "Monte Carlo":
            n = opts.intervals or (
                DEFAULT_COUNTS[method]
                if delta is None
                else max(4000, math.ceil((b - a) / delta) * 20)
            )
            if n > opts.max_evaluations:
                raise NumericalConvergenceError(
                    "Monte Carlo sample count exceeds the evaluation budget."
                )
            if n < 2:
                raise ValueError(
                    "Monte Carlo requires at least two samples to estimate uncertainty."
                )
            strata = min(200, n // 2, max(20, int(math.sqrt(n))))
            rng = np.random.default_rng(opts.seed)
            sizes = np.full(strata, n // strata, dtype=int)
            sizes[: n % strata] += 1
            width = (b - a) / strata
            value, variance = 0.0, 0.0
            previous = None
            for i, size in enumerate(sizes):
                values = f(a + (i + rng.random(int(size))) * width)
                value += width * float(np.mean(values))
                spread = float(np.var(values, ddof=1)) if size > 1 else 0.0
                variance += width**2 * spread / size
                mean = float(np.mean(values))
                if spread == 0 and previous is not None and mean != previous:
                    # A jump next to a stratum's end can lie between its samples.
                    variance += (width * (mean - previous) / (size + 1)) ** 2
                previous = mean
            error = math.sqrt(variance)
            parameter = {"samples": n, "strata": strata, "seed": opts.seed}
        elif method in {"Rectangle", "Trapezoidal", "Simpson", "Simpson 3/8"}:
            default = DEFAULT_COUNTS[method]
            n = opts.intervals or (default if delta is None else max(2, math.ceil((b - a) / delta)))
            value, n, coarse = _fixed_with_coarse(f, method, a, b, n)
            error = (
                abs(value - coarse) / (15 if method.startswith("Simpson") else 3)
                if n >= 4
                else float("inf")
            )
            if error <= max(opts.epsabs, opts.epsrel * abs(value)):
                error = max(error, _independent_difference(f, method, a, b, n, value, points))
            parameter = {"intervals": n, "step": (b - a) / n}
        else:
            raise ValueError(f"Unknown numerical method: {method}")
    target = max(opts.epsabs, opts.epsrel * abs(value))
    status = "converged" if error <= target else "tolerance_not_met"
    kind = "standard_error" if method == "Monte Carlo" else "estimated_absolute_error"
    if progress_callback:
        progress_callback(100)
    return (
        sign * float(value),
        float(error),
        {
            "requested_method": requested,
            "method": method,
            "reason": reason,
            "evaluations": f.count,
            "status": status,
            "error_kind": kind,
            "estimated_error": float(error),
            "target": target,
            "parameters": parameter,
            "elapsed": time.perf_counter() - f.started,
        },
    )
