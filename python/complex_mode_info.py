"""What complex mode tells the user about engines, methods and step sizes, without Qt.

Every piece here answers a question the user has while choosing: what an
engine is good at, what a method computes and how fast its error falls, what
a step size Δx will actually do, and which pieces a fixed rule integrated.
"""

from __future__ import annotations

import math
from typing import NamedTuple

# engine: (strength shown on its card, longer description for the tooltip)
ENGINE_INFO = {
    "sympy": (
        "General purpose · steps",
        "SymPy handles definite, indefinite and improper integrals, with steps for common rules.",
    ),
    "rubi": (
        "Textbook rules · full derivation",
        "The Rubi rules give every step of the derivation, but they do not cover every integrand.",
    ),
    "fricas": (
        "Best antiderivatives · no steps",
        "FriCAS finds the most antiderivatives here, including special functions, without steps.",
    ),
    "giac": (
        "Fast, broad · no steps",
        "Giac, the engine behind KhiCAS, is fast and covers many integrals, without steps.",
    ),
}

# method: (what it computes, how its error behaves)
METHOD_INFO = {
    "Adaptive Gauss-Kronrod": (
        "21-point Gauss–Kronrod rule on pieces split where the error is largest (QUADPACK)",
        "Very high order; keeps splitting until the error target is met",
    ),
    "Oscillatory Quadrature": (
        "Weighted QUADPACK rule for f(x)·sin(ωx) or f(x)·cos(ωx)",
        "Stays accurate when the integrand oscillates quickly",
    ),
    "Trapezoidal": (
        "(Δx/2)·[f₀ + 2f₁ + 2f₂ + … + 2fₙ₋₁ + fₙ]",
        "Error falls like Δx²: halving Δx divides it by about 4",
    ),
    "Simpson": (
        "(Δx/3)·[f₀ + 4f₁ + 2f₂ + 4f₃ + … + 4fₙ₋₁ + fₙ], a parabola over each pair",
        "Error falls like Δx⁴: halving Δx divides it by about 16",
    ),
    "Rectangle": (
        "Δx·[f(m₁) + f(m₂) + … + f(mₙ)], the midpoint mᵢ of each subinterval",
        "Error falls like Δx²: halving Δx divides it by about 4",
    ),
    "Romberg": (
        "Trapezoidal rules with Δx halved repeatedly, combined by Richardson extrapolation",
        "Each level raises the order by 2 for smooth integrands",
    ),
    "Gaussian Quadrature": (
        "Gauss–Legendre nodes and weights on each piece",
        "Exact for polynomials up to degree 2m − 1 with m nodes",
    ),
    "Simpson 3/8": (
        "(3Δx/8)·[f₀ + 3f₁ + 3f₂ + 2f₃ + … + 3fₙ₋₁ + fₙ], a cubic over each three",
        "Error falls like Δx⁴: halving Δx divides it by about 16",
    ),
    "Adaptive Simpson": (
        "Simpson's rule, halving each piece until the two estimates agree",
        "Error falls like Δx⁴ on each piece; small pieces only where needed",
    ),
    "Monte Carlo": (
        "(b − a) × the average of f at stratified random points",
        "Error falls like 1/√N: four times the samples halves it",
    ),
}

# The defaults and rounding of integration_engine.integrate_numerically.
_DEFAULT_PANELS = {"Rectangle": 1000, "Trapezoidal": 2000, "Simpson": 2000, "Simpson 3/8": 300}
_DEFAULT_SAMPLES = 8000
BAD_STEP = "Step size must be a positive number"
MAX_DRAWN_PANELS = 60


def _panels(method: str, n: int) -> int:
    if method == "Simpson" and n % 2:
        return n + 1
    if method == "Simpson 3/8":
        return n + (-n) % 3
    return n


def _width(lower: str, upper: str) -> float | None:
    from parser_utils import parse_input_to_float

    if not (lower.strip() and upper.strip()):
        return None
    try:
        a, b = parse_input_to_float(lower), parse_input_to_float(upper)
    except Exception:
        return None
    if not (math.isfinite(a) and math.isfinite(b)) or a == b:
        return None
    return abs(b - a)


def step_preview(method: str, lower: str, upper: str, delta: str) -> str:
    """What the step size will do for ``method`` on these limits, or "" when there is nothing to say."""
    if method not in _DEFAULT_PANELS and method != "Monte Carlo":
        return ""
    width = _width(lower, upper)
    if width is None:
        return ""
    if not delta.strip():
        if method == "Monte Carlo":
            return f"Default: {_DEFAULT_SAMPLES} samples"
        n = _DEFAULT_PANELS[method]
        return f"Default: n = {n} subintervals, Δx = {width / n:.6g}"
    from parser_utils import parse_input_to_float

    try:
        step = parse_input_to_float(delta)
    except Exception:
        return BAD_STEP
    if not math.isfinite(step) or step <= 0:
        return BAD_STEP
    asked = max(2, math.ceil(width / step))
    if method == "Monte Carlo":
        return f"{max(4000, asked * 20)} samples"
    n = _panels(method, asked)
    why = ""
    if n != asked:
        why = (
            " (Simpson needs an even n)"
            if method == "Simpson"
            else " (Simpson 3/8 needs a multiple of 3)"
        )
    return f"n = {n} subintervals{why}, Δx = {width / n:.6g}"


class Shapes(NamedTuple):
    """Closed polygons (xs, ys) of the pieces a rule integrated, the sample points, and a note."""

    polygons: list
    points: tuple
    note: str = ""


# Subintervals per piece: one rectangle or trapezoid, a parabola over two, a cubic over three.
_PIECE = {"Rectangle": 1, "Trapezoidal": 1, "Simpson": 2, "Simpson 3/8": 3}
_CURVE_SAMPLES = 41


def rule_shapes(func: str, method: str, segments: list) -> Shapes | None:
    """The pieces a fixed rule used on each segment; None for methods without fixed pieces."""
    if method not in _PIECE:
        return None
    total = sum(_segment_panels(segment) for segment in segments)
    if total > MAX_DRAWN_PANELS:
        return Shapes([], ([], []), f"n = {total}: too many subintervals to draw")
    import numpy as np
    from numeric_methods import build_numeric_callable
    from parser_utils import evaluate_symbolic_function

    function = build_numeric_callable(evaluate_symbolic_function(func))

    def values(xs):
        with np.errstate(all="ignore"):
            try:
                ys = np.asarray(function(np.asarray(xs, dtype=float)), dtype=float)
            except Exception:
                return np.full(len(xs), np.nan)
        return np.broadcast_to(ys, np.shape(xs)).astype(float)

    polygons, point_x, point_y = [], [], []
    for segment in segments:
        n = _segment_panels(segment)
        a, b = sorted((float(segment["lower"]), float(segment["upper"])))
        if n < 1 or a == b:
            continue
        nodes = np.linspace(a, b, n + 1)
        if method == "Rectangle":
            samples = (nodes[:-1] + nodes[1:]) / 2
            heights = values(samples)
            for left, right, height in zip(nodes[:-1], nodes[1:], heights, strict=True):
                if math.isfinite(height):
                    polygons.append(([left, left, right, right, left], [0, height, height, 0, 0]))
        else:
            samples = nodes
            heights = values(nodes)
            step = _PIECE[method]
            for start in range(0, n - step + 1, step):
                xs, ys = nodes[start : start + step + 1], heights[start : start + step + 1]
                if not np.all(np.isfinite(ys)):
                    continue
                if step == 1:  # A trapezoid: the chord between the two samples.
                    curve_x, curve_y = xs, ys
                else:  # The parabola or cubic through the samples, as the rule assumes.
                    curve_x = np.linspace(xs[0], xs[-1], _CURVE_SAMPLES)
                    curve_y = np.polyval(np.polyfit(xs, ys, step), curve_x)
                polygons.append(
                    (
                        [xs[0], *curve_x.tolist(), xs[-1], xs[0]],
                        [0.0, *curve_y.tolist(), 0.0, 0.0],
                    )
                )
        finite = np.isfinite(heights)
        point_x.extend(samples[finite].tolist())
        point_y.extend(heights[finite].tolist())
    return Shapes(polygons, (point_x, point_y))


def rank_comparison(rows: list[dict]) -> list[tuple[dict, str]]:
    """Compare Methods rows, most accurate first, with the most accurate and the fastest marked.

    Accuracy is the actual error when an exact value is known, else the error
    estimate. Rows that did not pass go last, unmarked.
    """

    def accuracy(row):
        value = row.get("actual_error")
        value = row.get("error") if value is None else value
        return math.inf if value is None or not math.isfinite(value) else abs(value)

    passed = sorted((row for row in rows if row.get("status") == "ok"), key=accuracy)
    others = [row for row in rows if row.get("status") != "ok"]
    best = passed[0] if passed else None
    fastest = min(passed, key=lambda row: row["time"]) if passed else None
    ranked = []
    for row in [*passed, *others]:
        marks = []
        if row is best:
            marks.append("★ Most accurate")
        if row is fastest:
            marks.append("⚡ Fastest")
        ranked.append((row, " · ".join(marks)))
    return ranked


def _segment_panels(segment: dict) -> int:
    parameters = (segment.get("diagnostics") or {}).get("parameters") or {}
    return int(parameters.get("intervals", 0))


__all__ = [
    "BAD_STEP",
    "ENGINE_INFO",
    "MAX_DRAWN_PANELS",
    "METHOD_INFO",
    "Shapes",
    "rank_comparison",
    "rule_shapes",
    "step_preview",
]
