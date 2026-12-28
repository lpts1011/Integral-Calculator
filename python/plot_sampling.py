"""Small graph previews and running integrals in the browser calculation worker."""

import math
import warnings
from functools import lru_cache

from numeric_methods import (
    build_numeric_callable,
    numeric_scalar,
    numeric_values,
)
from parser_utils import evaluate_symbolic_function, parse_input_to_float

import calengine as np


def _quad(function, a, b):
    """Reject failed integration, including a pole mistaken for cancellation."""
    from scipy.integrate import IntegrationWarning, quad

    with warnings.catch_warnings():
        warnings.simplefilter("error", IntegrationWarning)
        warnings.simplefilter("ignore", RuntimeWarning)
        value, error = quad(lambda x: numeric_scalar(function, x), a, b, limit=50)
    if not math.isfinite(value) or error > 1e-7 * max(1, abs(value)):
        raise ValueError("Unreliable area")
    return float(value)


def preview_curve(context):
    """Only sample the current expression. No history, symbolic integration or Matplotlib."""
    a, b = (parse_input_to_float(context[key]) for key in ("lower", "upper"))
    if not (math.isfinite(a) and math.isfinite(b)) or a == b:
        return None
    expr = evaluate_symbolic_function(context["resolved_func"])
    function = build_numeric_callable(expr)
    lo, hi = sorted((a, b))
    margin = (hi - lo) / 10
    xs = np.linspace(lo - margin, hi + margin, 601)
    with np.errstate(all="ignore"):
        ys = numeric_values(function, xs)
    if not np.isfinite(ys[50:551]).any():
        return None
    try:
        area = _quad(function, a, b)
    except Exception:
        area = None
    return {
        "limits": [a, b],
        "domain": [float(xs[0]), float(xs[-1])],
        "ys": [float(y) if math.isfinite(y) else None for y in ys],
        "area": area,
    }


@lru_cache(maxsize=2)
def _rule(order):
    return np.polynomial.legendre.leggauss(order)


def _integrals(function, edges, order):
    # Evaluate all frames in one NumPy call. Gauss nodes stay off the endpoints.
    nodes, weights = _rule(order)
    half = np.diff(edges) / 2
    xs = edges[:-1, None] + half[:, None] * (nodes + 1)
    with np.errstate(all="ignore"):
        ys = numeric_values(function, xs.ravel()).reshape(xs.shape)
        return half * (ys @ weights)


def running_area(text, a, b, total):
    """Accumulate signed pieces, with extra resolution near integrable singularities."""
    from interval_utils import find_piecewise_breakpoints
    from special_points import candidate_points
    from step_functions import jump_points

    if not all(map(math.isfinite, (a, b, total))) or a == b:
        return None
    lo, hi = sorted((a, b))
    expr = evaluate_symbolic_function(text)
    function = build_numeric_callable(expr)
    points = (
        candidate_points(expr, lo, hi)
        + find_piecewise_breakpoints(expr, lo, hi)
        + jump_points(expr, lo, hi)
    )
    splits = sorted({lo, hi, *(float(x) for x in points if lo < float(x) < hi)})
    if len(splits) > 128:
        return None
    # Cluster frames at each endpoint. Keep a uniform grid too, so ordinary
    # points such as a quarter of the way across are represented exactly.
    grid = [np.linspace(lo, hi, 401)]
    for left, right in zip(splits[:-1], splits[1:], strict=True):
        count = max(8, round(100 * (right - left) / (hi - lo)))
        t = np.sin(np.linspace(0, math.pi / 2, count + 1)) ** 2
        grid.append(left + (right - left) * t[1:-1])
    samples = np.unique(np.concatenate(grid))
    tolerance = (hi - lo) * 1e-14
    samples = samples[np.r_[True, np.diff(samples) > tolerance]]
    # Near a split keep the true singularity, never a slightly offset grid point.
    nearest = np.searchsorted(splits, samples)
    bounds = np.asarray(splits)
    away = (samples - bounds[nearest - 1] > tolerance) & (bounds[nearest] - samples > tolerance)
    edges = np.sort(np.concatenate([samples[away], bounds]))
    coarse = _integrals(function, edges, 8)
    pieces = _integrals(function, edges, 16)
    retry = np.flatnonzero(
        ~np.isfinite(pieces)
        | ~np.isfinite(coarse)
        | (np.abs(pieces - coarse) > 1e-10 * np.maximum(1, np.abs(pieces)))
    )
    if len(retry) > 32:
        return None
    for i in retry:
        pieces[i] = _quad(function, float(edges[i]), float(edges[i + 1]))
    if a > b:
        edges, pieces = edges[::-1], -pieces[::-1]
    running = np.r_[0.0, np.cumsum(pieces)]
    error = total - running[-1]
    if not np.isfinite(running).all() or abs(error) > 1e-7 * max(1, abs(total)):
        return None
    # As on desktop, spread the tiny roundoff correction across the sweep.
    running += error * ((edges - a) / (b - a))
    running[-1] = total
    return {"positions": edges.tolist(), "sums": running.tolist()}
