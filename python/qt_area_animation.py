"""Area sweep: an animation of how a definite integral adds up area.

A vertical line sweeps from the lower limit to the upper limit. Behind it the
area between the curve and the x-axis fills in, green where it is added and
red where it is subtracted, and a running total counts up to the integral's
value. It is meant for people who have not met integrals: the integral is the
area above the x-axis minus the area below it. Once the sweep ends, the line
follows the mouse and the total shows the area up to the line.

``sweep_data`` does the numerical work and needs no Qt, so it can run in a
background thread; ``AreaSweepAnimator`` draws the frames on the graph.
"""

from __future__ import annotations

import contextlib
import math
import warnings
from itertools import pairwise
from typing import Any

from numeric_methods import (
    build_numeric_callable,
    find_symbolic_singularities,
    numeric_scalar,
    numeric_values,
)
from parser_utils import evaluate_symbolic_function
from plot_utils import _shading_samples
from PySide6.QtCore import QObject, QTimer, Signal
from variable_names import swap_prose

import calengine as np

# At normal speed, about five seconds: FRAMES steps of FRAME_MS milliseconds.
FRAMES = 150
FRAME_MS = 33
# The speeds the slider offers, as multiples of normal speed.
SPEEDS = (
    0.2,
    0.25,
    0.3,
    0.4,
    0.5,
    0.6,
    0.75,
    1.0,
    1.25,
    1.5,
    2.0,
    2.5,
    3.0,
    4.0,
    5.0,
    6.0,
    8.0,
    10.0,
)

# Curve samples for the filled area.
SAMPLES = 3001
# Text shown on the graph; the interface language replaces it.
ANIMATION_LABELS = {
    "animation_running": "Area so far: {}",
    "animation_total": "Total: {}",
    "animation_total_hint": "This total is the value of the integral",
    "animation_adding": "Curve above the x-axis: adding",
    "animation_subtracting": "Curve below the x-axis: subtracting",
    "animation_reverse_adding": "Right to left, curve below the x-axis: adding",
    "animation_reverse_subtracting": "Right to left, curve above the x-axis: subtracting",
    "animation_mouse_range": "From x = {} to x = {}",
    "animation_mouse_tip": "Move the mouse over the graph to move the line",
}


def _piece_integral(function, left: float, right: float, x_vals, y_vals) -> float:
    """∫ from left to right (signed), by quadrature or, failing that, the samples."""
    from scipy.integrate import quad

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            value, _ = quad(lambda t: numeric_scalar(function, t), left, right, limit=50)
        if math.isfinite(value):
            return float(value)
    except Exception:
        pass
    lo, hi = sorted((left, right))
    inside = (x_vals >= lo) & (x_vals <= hi) & np.isfinite(y_vals)
    if inside.sum() < 2:
        return 0.0
    value = float(np.trapezoid(y_vals[inside], x_vals[inside]))
    return value if right >= left else -value


def sweep_data(
    func_str: str,
    start: float,
    end: float,
    total: float,
    frames: int = FRAMES,
    samples: int = SAMPLES,
) -> dict[str, Any]:
    """Curve samples and the running total at each frame of a sweep from start to end.

    The running total is the integral from ``start`` to each frame's position.
    It ends exactly at ``total``, the calculator's result: any small difference
    from the frame-by-frame quadrature is spread evenly over the frames, so the
    count never jumps at the end.
    """
    if not (math.isfinite(start) and math.isfinite(end) and math.isfinite(total)) or start == end:
        raise ValueError("The area animation needs finite, different limits and a finite result.")
    expr = evaluate_symbolic_function(func_str)
    function = build_numeric_callable(expr)
    lo, hi = sorted((start, end))
    x_vals = np.linspace(lo, hi, samples)
    with np.errstate(all="ignore"):
        y_vals = np.asarray(numeric_values(function, x_vals), dtype=float)
    y_vals[~np.isfinite(y_vals)] = np.nan
    for point in find_symbolic_singularities(expr, lo, hi):
        position = np.searchsorted(x_vals, float(point))
        y_vals[max(0, position - 1) : min(len(y_vals), position + 1)] = np.nan
    x_vals, y_vals = _shading_samples(x_vals, y_vals, lo, hi)

    positions = np.linspace(start, end, frames + 1)
    running = [0.0]
    for left, right in pairwise(positions):
        running.append(
            running[-1] + _piece_integral(function, float(left), float(right), x_vals, y_vals)
        )
    correction = total - running[-1]
    running = [value + correction * index / frames for index, value in enumerate(running)]
    running[-1] = float(total)
    return {
        "x": x_vals,
        "y": y_vals,
        "positions": [float(value) for value in positions],
        "running": running,
        "total": float(total),
    }


def _sample_integral(x_vals, y_vals, left: float, right: float) -> float:
    """∫ from left to right (signed) by the trapezoid rule on the curve samples."""
    if left == right:
        return 0.0
    lo, hi = sorted((left, right))
    inside = (x_vals > lo) & (x_vals < hi)
    with np.errstate(all="ignore"):
        ends = np.interp([lo, hi], x_vals, y_vals)
    xs = np.concatenate(([lo], x_vals[inside], [hi]))
    ys = np.concatenate(([ends[0]], y_vals[inside], [ends[1]]))
    finite = np.isfinite(ys)
    if finite.sum() < 2:
        return 0.0
    value = float(np.trapezoid(ys[finite], xs[finite]))
    return value if right >= left else -value


def area_at(data: dict[str, Any], position: float) -> tuple[float, float]:
    """The area from the sweep's start to ``position``, kept between the limits.

    Returns the position actually used and the area. The area agrees with the
    running total at every frame of the sweep; between two frames the curve
    samples fill in the rest, so the value changes smoothly with the position.
    """
    positions, running = data["positions"], data["running"]
    start, end = positions[0], positions[-1]
    lo, hi = sorted((start, end))
    position = min(max(float(position), lo), hi)
    if position == end:
        return position, float(running[-1])
    steps = len(positions) - 1
    frame = min(max(int((position - start) / (end - start) * steps), 0), steps - 1)
    left, right = positions[frame], positions[frame + 1]
    x_vals, y_vals = data["x"], data["y"]
    piece = _sample_integral(x_vals, y_vals, left, position)
    # The samples miss a little of what the quadrature found in this frame;
    # spread that difference across the frame so the area meets the next frame.
    missed = running[frame + 1] - running[frame] - _sample_integral(x_vals, y_vals, left, right)
    share = (position - left) / (right - left)
    return position, float(running[frame] + piece + missed * share)


def format_running(value: float) -> str:
    """A running total with its sign, short enough to read while it changes."""
    if abs(value) < 5e-13:
        value = 0.0
    return f"{value:+.6g}"


def format_total(value: float) -> str:
    return f"{value:.10g}"


def format_speed(speed: float) -> str:
    return f"{speed:g}×"


def format_position(value: float) -> str:
    if abs(value) < 5e-13:
        value = 0.0
    return f"{value:.4g}"


class AreaSweepAnimator(QObject):
    """Draws one sweep on an existing graph, frame by frame."""

    finished = Signal()

    def __init__(
        self,
        axes,
        canvas,
        theme: dict[str, str] | None = None,
        labels: dict[str, object] | None = None,
        frame_ms: int = FRAME_MS,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.axes = axes
        self.canvas = canvas
        self.theme = theme or {}
        self.labels = {
            **ANIMATION_LABELS,
            **{k: v for k, v in (labels or {}).items() if k in ANIMATION_LABELS},
        }
        self.timer = QTimer(self)
        self.timer.setInterval(frame_ms)
        self.timer.timeout.connect(self.step)
        self.data: dict[str, Any] | None = None
        # How far the sweep has gone, from 0 to 1, and how fast it goes.
        self.progress = 0.0
        self._speed = 1.0
        self._area = 0.0
        self._artists: list[Any] = []
        self._line = None
        self._total_text = None
        self._hint_text = None
        self._fills: list[Any] = []
        # Where the line was last put after the sweep: a position, or "total".
        self._shown_at: float | str | None = None

    # Lifecycle.

    @property
    def playing(self) -> bool:
        return self.timer.isActive()

    @property
    def speed(self) -> float:
        return self._speed

    @speed.setter
    def speed(self, value: float) -> None:
        """A multiple of normal speed, from the slowest to the fastest in SPEEDS.

        It takes effect at once, also during a sweep.
        """
        self._speed = min(max(float(value), SPEEDS[0]), SPEEDS[-1])

    def start(self, data: dict[str, Any]) -> None:
        """Start a sweep on a graph that shows the curve without its shading."""
        self.stop()
        self.data = data
        self.progress = 0.0
        self._area = 0.0
        start = data["positions"][0]
        accent = self.theme.get("accent", "tab:blue")
        text_color = self.theme.get("fg", "black")

        def box():
            return {
                "boxstyle": "round,pad=0.35",
                "facecolor": self.theme.get("panel", "white"),
                "edgecolor": self.theme.get("grid", "0.8"),
                "alpha": 0.92,
            }

        self._line = self.axes.axvline(start, color=accent, linewidth=2.2, zorder=4)
        # Top left, in the space the graph leaves above the curve during a sweep.
        self._total_text = self.axes.text(
            0.015,
            0.975,
            self._running_text(0.0),
            transform=self.axes.transAxes,
            ha="left",
            va="top",
            fontsize=12,
            fontweight="bold",
            color=text_color,
            bbox=box(),
            zorder=5,
        )
        self._hint_text = self.axes.text(
            0.015,
            0.885,
            " ",
            transform=self.axes.transAxes,
            ha="left",
            va="top",
            fontsize=10,
            color=text_color,
            bbox=box(),
            zorder=5,
        )
        self._artists = [self._line, self._total_text, self._hint_text]
        self.canvas.draw_idle()
        self.timer.start()

    def stop(self) -> None:
        """Stop and remove everything this sweep drew."""
        self.timer.stop()
        for artist in self._artists + self._fills:
            with contextlib.suppress(Exception):
                artist.remove()
        self._artists = []
        self._fills = []
        self._line = self._total_text = self._hint_text = None
        self._shown_at = None
        self.data = None

    @property
    def can_follow(self) -> bool:
        """True once a sweep has ended and its drawing is still on the graph."""
        return self.data is not None and not self.playing and self._line is not None

    # Frames.

    def step(self) -> None:
        if self.data is None:
            self.timer.stop()
            return
        positions = self.data["positions"]
        start, end = positions[0], positions[-1]
        # At normal speed one step moves the line by one frame of the sweep data.
        self.progress = min(1.0, self.progress + self._speed / (len(positions) - 1))
        if self.progress >= 1.0 - 1e-9:
            self.timer.stop()
            self.show_total()
            self.finished.emit()
            return
        position = start + (end - start) * self.progress
        _, area = area_at(self.data, position)
        added, self._area = area - self._area, area
        self._fill(start, position)
        self._line.set_xdata([position, position])
        self._total_text.set_text(self._running_text(area))
        if abs(added) > 1e-15:
            self._set_hint(added > 0, end >= start)
        self.canvas.draw_idle()

    # After the sweep: the line follows the mouse.

    def follow(self, position: float) -> None:
        """Move the line to ``position`` and show the area from the start up to it."""
        if not self.can_follow:
            return
        start = self.data["positions"][0]
        position, area = area_at(self.data, position)
        if position == self._shown_at:
            return
        self._shown_at = position
        self._fill(start, position)
        self._line.set_xdata([position, position])
        self._total_text.set_text(self._running_text(area))
        self._hint_text.set_text(
            str(self.labels["animation_mouse_range"]).format(
                format_position(start), format_position(position)
            )
        )
        self._hint_text.set_color(self.theme.get("fg", "black"))
        self.canvas.draw_idle()

    def show_total(self) -> None:
        """Show the whole area, the line at the end, and the integral's value."""
        if self.data is None or self._line is None or self._shown_at == "total":
            return
        positions = self.data["positions"]
        self._shown_at = "total"
        self._fill(positions[0], positions[-1])
        self._line.set_xdata([positions[-1], positions[-1]])
        self._total_text.set_text(
            str(self.labels["animation_total"]).format(format_total(self.data["total"]))
        )
        self._hint_text.set_text(
            f"{self.labels['animation_total_hint']}\n{self.labels['animation_mouse_tip']}"
        )
        self._hint_text.set_color(self.theme.get("fg", "black"))
        self.canvas.draw_idle()

    def _running_text(self, value: float) -> str:
        return str(self.labels["animation_running"]).format(format_running(value))

    def _set_hint(self, adding: bool, forward: bool) -> None:
        key = (
            ("animation_adding" if adding else "animation_subtracting")
            if forward
            else ("animation_reverse_adding" if adding else "animation_reverse_subtracting")
        )
        self._hint_text.set_text(str(self.labels[key]))
        self._hint_text.set_color(self._color(adding))

    def _color(self, adding: bool) -> str:
        if adding:
            return self.theme.get("success", "tab:green")
        return self.theme.get("danger", "tab:red")

    def _fill(self, left: float, right: float) -> None:
        """Shade the area between the curve and the x-axis from left to right.

        The whole swept area is drawn again each frame as one shape per
        colour, so no seams show between frames.
        """
        for patch in self._fills:
            patch.remove()
        self._fills = []
        x_vals, y_vals = self.data["x"], self.data["y"]
        lo, hi = sorted((left, right))
        inside = (x_vals > lo) & (x_vals < hi)
        with np.errstate(all="ignore"):
            ends = np.interp([lo, hi], x_vals, y_vals)
        xs = np.concatenate(([lo], x_vals[inside], [hi]))
        ys = np.concatenate(([ends[0]], y_vals[inside], [ends[1]]))
        finite = np.isfinite(ys)
        forward = right >= left
        # Going right, area above the axis is added; going left, it is subtracted.
        above_added = forward
        for above in (True, False):
            mask = finite & ((ys >= 0) if above else (ys <= 0))
            if not mask.any():
                continue
            patch = self.axes.fill_between(
                xs,
                0,
                ys,
                where=mask,
                color=self._color(above == above_added),
                alpha=0.35,
                linewidth=0,
                zorder=2,
            )
            self._fills.append(patch)


def labels_from(text: dict[str, object] | None) -> dict[str, object]:
    """The animation's text from the interface text, falling back to English."""
    labels = {key: (text or {}).get(key, value) for key, value in ANIMATION_LABELS.items()}
    variable = str((text or {}).get("variable", "x"))
    key = "animation_mouse_range"
    return {**labels, key: swap_prose(str(labels[key]), variable)}


__all__ = [
    "ANIMATION_LABELS",
    "AreaSweepAnimator",
    "FRAMES",
    "FRAME_MS",
    "SPEEDS",
    "area_at",
    "format_position",
    "format_running",
    "format_speed",
    "format_total",
    "labels_from",
    "sweep_data",
]
