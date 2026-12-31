"""QtAgg container for the calculator's existing plot implementation."""

from __future__ import annotations

import math
import time
from typing import Any

from matplotlib.backend_bases import MouseButton
from matplotlib.backend_tools import Cursors
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from plot_utils import AREA_GIDS, clear_plot, draw_area, plot_embedded, quick_area
from PySide6.QtCore import QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qt_area_animation import AreaSweepAnimator, labels_from, sweep_data
from qt_async import run_in_background
from theme_utils import apply_plot_theme

FOLLOW_INTERVAL_MS = 33
# Room on each side of a finite interval, so the a and b lines can be grabbed.
MARGIN = 0.10
# How close (in pixels) a press must be to a limit's line to grab it.
GRAB_PIXELS = 6


# On macOS, Qt draws its own wait and size-all cursors, and creating either one
# aborts the app on current macOS releases. Matplotlib asks for them while it
# redraws and in pan mode, so the graph
# uses the equivalent system cursors instead.
SAFE_CURSORS = {
    Cursors.WAIT: Qt.CursorShape.BusyCursor,
    Cursors.MOVE: Qt.CursorShape.OpenHandCursor,
}


class _PlotCanvas(FigureCanvasQTAgg):
    def set_cursor(self, cursor):
        if cursor in SAFE_CURSORS:
            self.setCursor(SAFE_CURSORS[cursor])
        else:
            super().set_cursor(cursor)


# Artists of the rule overlay, removed and redrawn with the graph.
RULE_GIDS = ("rule_shape", "rule_points", "rule_note")
DRAG_GID = "drag_value"


def drag_label(function: str, lower: float, upper: float) -> str:
    """ "≈ value" for the preview; "≈ —" when it diverges; "" when f is undefined there."""
    area = quick_area(function, lower, upper)
    if area is not None:
        return f"≈ {area:.6g}"
    return "≈ —" if _defined_somewhere(function, lower, upper) else ""


def _defined_somewhere(function: str, lower: float, upper: float) -> bool:
    from numeric_methods import build_numeric_callable, numeric_values
    from parser_utils import evaluate_symbolic_function

    import calengine as np

    try:
        callable_ = build_numeric_callable(evaluate_symbolic_function(function))
        with np.errstate(all="ignore"):
            values = np.asarray(
                numeric_values(callable_, np.linspace(lower, upper, 33)), dtype=float
            )
    except Exception:
        return False
    return bool(np.isfinite(values).any())


class _GraphToolbar(NavigationToolbar2QT):
    """matplotlib's toolbar without its forms for margins and line styles, whose changes
    the next zoom would undo."""

    toolitems = tuple(
        (name, {"Home": "Reset view", "Save": "Save graph"}.get(name, tip), icon, method)
        for name, tip, icon, method in NavigationToolbar2QT.toolitems
        if name not in ("Subplots", "Customize")
    )


class QtPlotWidget(QWidget):
    """Embed the existing calculator plot in a Qt widget."""

    # "idle", "playing" or "finished": the area animation's state.
    animation_state_changed = Signal(str)
    # A limit's line was dragged and let go: (lower, upper), each keeping its role.
    limits_dragged = Signal(float, float)

    def __init__(self, parent: QWidget | None = None, theme: dict[str, str] | None = None):
        super().__init__(parent)
        self.figure = Figure(figsize=(8, 5.2), dpi=100)
        self.axes = self.figure.add_subplot(111)
        self.ax = self.axes
        self.canvas = _PlotCanvas(self.figure)
        self.toolbar = _GraphToolbar(self.canvas, self)
        self.theme = theme
        self.labels: dict[str, object] | None = None
        self._last_plot = None
        # Complex mode: the pieces a fixed rule integrated (complex_mode_info.Shapes).
        self._rule_overlay = None
        self._plotted = False
        self._rendering = False
        self.animation_state = "idle"
        self._animation_generation = 0
        self._animator = AreaSweepAnimator(self.axes, self.canvas, theme, parent=self)
        self._animator.finished.connect(lambda: self._set_animation_state("finished"))
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.setInterval(150)
        self._zoom_timer.timeout.connect(self._resample_zoom)
        # After the area animation, the line follows the mouse over the graph.
        # Each move redraws two shaded areas, so quick moves are merged into
        # at most one redraw every FOLLOW_INTERVAL_MS (about 30 a second).
        self._follow_timer = QTimer(self)
        self._follow_timer.setSingleShot(True)
        self._follow_timer.timeout.connect(self._apply_follow)
        self._pending_follow: tuple[float | None] | None = None
        self._last_follow = -math.inf
        # Dragging a limit: the preview is redrawn at the same steady rate.
        self._drag: dict | None = None
        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.timeout.connect(self._apply_drag)
        self._drag_pending = False
        self._last_drag = -math.inf
        self._hover_cursor = False
        self._drag_text = ""
        # The function whose curve is on the axes now (None after a clear or a sweep).
        self._drawn_function: str | None = None
        self.canvas.mpl_connect("button_press_event", self._mouse_pressed)
        self.canvas.mpl_connect("button_release_event", self._mouse_released)
        self.canvas.mpl_connect("motion_notify_event", self._mouse_moved)
        self.canvas.mpl_connect("axes_leave_event", self._mouse_left)
        self.canvas.mpl_connect("figure_leave_event", self._mouse_left)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas, stretch=1)
        self.toolbar.setIconSize(QSize(18, 18))
        # Every button stays visible beside the animation's controls.
        self.toolbar.setMinimumWidth(self.toolbar.sizeHint().width())
        self.controls = QHBoxLayout()
        self.controls.setContentsMargins(0, 0, 0, 0)
        self.controls.addWidget(self.toolbar)
        self.controls.addStretch(1)
        layout.addLayout(self.controls)
        if theme:
            apply_plot_theme(self.figure, self.axes, theme)
        self.clear()

    def add_controls(self, widget: QWidget) -> None:
        """Put more controls for the graph in the row of its toolbar."""
        self.controls.addWidget(widget)

    def set_variable(self, variable: str) -> None:
        """The letter the next graph is drawn over."""
        self.labels = {**(self.labels or {}), "variable": variable}

    def set_theme(self, theme: dict[str, str] | None) -> None:
        self.theme = theme
        self._animator.theme = theme or {}
        if theme:
            apply_plot_theme(self.figure, self.axes, theme)
        self.canvas.draw_idle()

    def set_labels(self, text: dict[str, object]) -> None:
        """Use translated graph labels from the interface text."""
        self.labels = {**text, "variable": (self.labels or {}).get("variable", "x")}
        if self._last_plot is None:
            self.clear()
        else:
            self._render_plot()

    def plot_function(
        self,
        func: Any,
        lower: float,
        upper: float,
        split_points: list[float] | None = None,
    ) -> None:
        """Plot through the shared sampling and rendering helper."""

        self._last_plot = (str(func), lower, upper, split_points)
        self._rule_overlay = None
        self._render_plot()

    def _render_plot(self, visible_limits=None):
        if self._last_plot is None:
            return
        self.stop_area_animation(redraw=False)
        function, lower, upper, points = self._last_plot
        self._rendering = True
        self._drag_text = ""
        self._drawn_function = None
        try:
            self._plotted = plot_embedded(
                function,
                lower,
                upper,
                self.axes,
                self.canvas,
                self.theme,
                split_points=points,
                visible_limits=visible_limits or self._default_limits(),
                labels=self.labels,
            )
            self.axes.callbacks.connect("xlim_changed", self._zoom_changed)
            if self._plotted:
                self._drawn_function = function
            self._draw_rule_overlay()
        finally:
            self._rendering = False
            self._zoom_timer.stop()

    def _default_limits(self):
        """The interval with MARGIN on each side; None for an infinite limit."""
        if self._last_plot is None:
            return None
        _function, lower, upper, _points = self._last_plot
        if not (math.isfinite(lower) and math.isfinite(upper)) or lower == upper:
            return None
        lo, hi = sorted((lower, upper))
        room = MARGIN * (hi - lo)
        return (lo - room, hi + room)

    def _zoom_changed(self, *_args):
        if not self._rendering and self._last_plot is not None:
            self._zoom_timer.start()

    def _resample_zoom(self):
        limits = self.axes.get_xlim()
        y_limits = self.axes.get_ylim()
        self._render_plot(limits)
        self.axes.set_ylim(*y_limits)
        self.canvas.draw_idle()

    def set_rule_overlay(self, shapes) -> None:
        """Show the rectangles, trapezoids or curved pieces a fixed rule used, over the graph."""
        self._rule_overlay = shapes
        self._draw_rule_overlay()
        self.canvas.draw_idle()

    def _draw_rule_overlay(self) -> None:
        for artist in [*self.axes.patches, *self.axes.lines, *self.axes.texts]:
            if artist.get_gid() in RULE_GIDS:
                artist.remove()
        shapes = self._rule_overlay
        if shapes is None or self._last_plot is None:
            return
        edge = (self.theme or {}).get("accent", "#000080")
        for xs, ys in shapes.polygons:
            for patch in self.axes.fill(
                xs, ys, facecolor="#f2c200", edgecolor=edge, alpha=0.35, linewidth=0.9, zorder=1.5
            ):
                patch.set_gid("rule_shape")
        point_x, point_y = shapes.points
        if point_x:
            self.axes.plot(
                point_x, point_y, "o", markersize=3.5, color=edge, zorder=3, gid="rule_points"
            )
        if shapes.note:
            self.axes.text(
                0.02,
                0.97,
                shapes.note,
                transform=self.axes.transAxes,
                va="top",
                fontsize=8,
                color="#404040",
                gid="rule_note",
            )

    def clear(self) -> None:
        self._drawn_function = None
        self.stop_area_animation(redraw=False)
        self._rule_overlay = None
        self._last_plot = None
        self._plotted = False
        self._zoom_timer.stop()
        clear_plot(self.axes, self.canvas, self.theme, self.labels)

    # Area animation: a line sweeps from the lower to the upper limit while
    # the area fills in and a running total counts up to ``total``.

    def has_plot(self) -> bool:
        """True when a definite integral's graph with finite limits is shown.

        A graph with an infinite limit is drawn too, but the area animation
        needs a finite end, so it does not count here.
        """
        if self._last_plot is None or not self._plotted:
            return False
        _function, lower, upper, _points = self._last_plot
        return math.isfinite(lower) and math.isfinite(upper)

    def play_area_animation(self, total: float) -> None:
        if not self.has_plot():
            return
        self.stop_area_animation(redraw=False)
        self._animation_generation += 1
        generation = self._animation_generation
        function, lower, upper, _points = self._last_plot
        self._set_animation_state("playing")
        run_in_background(
            QThreadPool.globalInstance(),
            lambda: sweep_data(function, lower, upper, total),
            on_result=lambda data: self._start_sweep(generation, data),
            on_error=lambda _error: self._sweep_failed(generation),
        )

    def set_animation_speed(self, speed: float) -> None:
        """A multiple of normal speed; it also changes a sweep that is playing."""
        self._animator.speed = speed

    def stop_area_animation(self, redraw: bool = True) -> None:
        """Stop the animation; with ``redraw``, show the usual shaded graph again."""
        self._animation_generation += 1
        was_active = self.animation_state != "idle"
        self._cancel_follow()
        self._animator.stop()
        self._set_animation_state("idle")
        if redraw and was_active:
            self._render_plot()

    def _start_sweep(self, generation: int, data) -> None:
        if generation != self._animation_generation or self._last_plot is None:
            return
        function, lower, upper, points = self._last_plot
        # The sweep adds its own artists: a later preview redraws from scratch.
        self._drawn_function = None
        self._rendering = True
        try:
            # The curve without its shading; the sweep fills the area in.
            drawn = plot_embedded(
                function,
                lower,
                upper,
                self.axes,
                self.canvas,
                self.theme,
                shade=False,
                split_points=points,
                visible_limits=self._default_limits(),
                labels=self.labels,
            )
            if drawn:
                # Settle the automatic limits now, keep the x-axis in view and
                # fix the scale, so the filling area never looks like a zoom
                # (a zoom redraws the graph and ends the animation).
                self.axes.get_xlim()
                bottom, top = self.axes.get_ylim()
                span = (top - bottom) or 1.0
                bottom, top = min(bottom, -0.05 * span), max(top, 0.05 * span)
                # Room above the curve for the running total and the legend.
                self.axes.set_ylim(bottom, top + 0.3 * (top - bottom))
                self.axes.set_autoscale_on(False)
                legend = self.axes.get_legend()
                if legend is not None:
                    legend.set_loc("upper right")
            self.axes.callbacks.connect("xlim_changed", self._zoom_changed)
        finally:
            self._rendering = False
            self._zoom_timer.stop()
        if not drawn:
            self._sweep_failed(generation)
            return
        self._animator.labels = labels_from(self.labels)
        self._animator.start(data)

    # Dragging the a and b lines. The preview is numerical only (quick_area);
    # the full calculation runs once, on release, through limits_dragged.

    def preview(self, function: str, lower: float, upper: float) -> None:
        """Redraw the curve and its area for these values in the current x-range."""
        self.stop_area_animation(redraw=False)
        self._rule_overlay = None
        if self._move_area(function, lower, upper):
            drawn = True
        else:
            drawn = self._preview_curve(function, lower, upper)
            self._drawn_function = function if drawn else None
        self._drag_text = drag_label(function, lower, upper) if drawn else ""
        if self._drag_text:
            self.axes.text(
                0.02,
                0.96,
                self._drag_text,
                transform=self.axes.transAxes,
                va="top",
                fontsize=11,
                fontweight="bold",
                color=(self.theme or {}).get("accent", "#000080"),
                gid=DRAG_GID,
            )
        self.canvas.draw_idle()

    def _move_area(self, function: str, lower: float, upper: float) -> bool:
        """Same curve, new limits: replace only the shading, the limit lines and the label.

        Clearing the axes rebuilds every tick and label, which was most of a
        preview frame's cost.
        """
        if function != self._drawn_function:
            return False
        curves = [line for line in self.axes.lines if str(line.get_label()).startswith("f(")]
        if len(curves) != 1:
            return False
        for artist in [
            *self.axes.collections,
            *self.axes.patches,
            *self.axes.lines,
            *self.axes.texts,
        ]:
            if artist.get_gid() in (*AREA_GIDS, *RULE_GIDS, DRAG_GID):
                artist.remove()
        x_vals, y_vals = curves[0].get_data()
        draw_area(self.axes, x_vals, y_vals, lower, upper, self.theme, self.labels)
        return True

    def _preview_curve(self, function: str, lower: float, upper: float) -> bool:
        limits = self.axes.get_xlim()
        self._rendering = True
        try:
            drawn = plot_embedded(
                function,
                lower,
                upper,
                self.axes,
                self.canvas,
                self.theme,
                visible_limits=limits,
                labels=self.labels,
            )
            self.axes.callbacks.connect("xlim_changed", self._zoom_changed)
        finally:
            self._rendering = False
            self._zoom_timer.stop()
        return drawn

    def drag_value_text(self) -> str:
        """The "≈ value" shown while dragging ("" when none is shown)."""
        return self._drag_text

    def _grab(self, event) -> str | None:
        """ "lower" or "upper" when the event is on a finite limit's line."""
        if self._last_plot is None or not self._plotted or event.x is None:
            return None
        _function, lower, upper, _points = self._last_plot
        if not (math.isfinite(lower) and math.isfinite(upper)):
            # An infinite limit cannot be dragged, nor the finite end of that integral:
            # the preview has no finite area to show.
            return None
        best = None
        for role, value in (("lower", lower), ("upper", upper)):
            distance = abs(self.axes.transData.transform((value, 0))[0] - event.x)
            if distance <= GRAB_PIXELS and (best is None or distance < best[0]):
                best = (distance, role)
        return None if best is None else best[1]

    def _data_x(self, event) -> float:
        return float(self.axes.transData.inverted().transform((event.x, event.y))[0])

    def _mouse_pressed(self, event) -> None:
        if event.button != MouseButton.LEFT or self.toolbar.mode or event.inaxes is not self.axes:
            return
        if self.animation_state == "playing":
            return
        role = self._grab(event)
        if role is None:
            return
        if self.animation_state == "finished":
            self.stop_area_animation(redraw=False)
        function, lower, upper, _points = self._last_plot
        self._drag = {
            "role": role,
            "function": function,
            "lower": lower,
            "upper": upper,
            "moved": False,
        }

    def _drag_to(self, event) -> None:
        drag = self._drag
        drag[drag["role"]] = self._data_x(event)
        drag["moved"] = True
        self._drag_pending = True
        if self._drag_timer.isActive():
            return
        waited_ms = (time.monotonic() - self._last_drag) * 1000
        if waited_ms >= FOLLOW_INTERVAL_MS:
            self._apply_drag()
        else:
            self._drag_timer.start(max(1, int(FOLLOW_INTERVAL_MS - waited_ms)))

    def _apply_drag(self) -> None:
        if not self._drag_pending or self._drag is None:
            return
        self._drag_pending = False
        self._last_drag = time.monotonic()
        drag = self._drag
        self.preview(drag["function"], drag["lower"], drag["upper"])

    def _flush_drag(self) -> None:
        """Draw a waiting drag move now."""
        self._drag_timer.stop()
        self._apply_drag()

    def _mouse_released(self, event) -> None:
        drag, self._drag = self._drag, None
        if drag is None:
            return
        self._drag_timer.stop()
        if not drag["moved"]:
            return
        if event.x is not None:
            drag[drag["role"]] = self._data_x(event)
        self._drag = drag
        self._drag_pending = True
        self._apply_drag()
        self._drag = None
        # The graph now shows the new limits; the calculation redraws it when done.
        self._last_plot = (drag["function"], drag["lower"], drag["upper"], None)
        self.limits_dragged.emit(float(drag["lower"]), float(drag["upper"]))

    def _update_hover(self, event) -> None:
        on_line = not self.toolbar.mode and self._grab(event) is not None
        if on_line:
            self.canvas.setCursor(Qt.CursorShape.SizeHorCursor)
        elif self._hover_cursor:
            self.canvas.setCursor(Qt.CursorShape.ArrowCursor)
        self._hover_cursor = on_line

    def _mouse_moved(self, event) -> None:
        if self._drag is not None:
            self._drag_to(event)
            return
        if event.button is None and not event.buttons:
            self._update_hover(event)
        if self.animation_state != "finished":
            return
        if self.toolbar.mode and (event.button is not None or event.buttons):
            # A drag with the pan or zoom tool moves the graph, not the line.
            return
        if event.inaxes is self.axes and event.xdata is not None:
            self._queue_follow(float(event.xdata))
        else:
            self._queue_follow(None)

    def _mouse_left(self, _event) -> None:
        self._cancel_follow()
        if self.animation_state == "finished":
            self._animator.show_total()

    def _queue_follow(self, position: float | None) -> None:
        """Move the line to ``position`` (None: show the total), at a steady rate."""
        self._pending_follow = (position,)
        if self._follow_timer.isActive():
            return
        waited_ms = (time.monotonic() - self._last_follow) * 1000
        if waited_ms >= FOLLOW_INTERVAL_MS:
            self._apply_follow()
        else:
            self._follow_timer.start(max(1, int(FOLLOW_INTERVAL_MS - waited_ms)))

    def _apply_follow(self) -> None:
        pending, self._pending_follow = self._pending_follow, None
        if pending is None or self.animation_state != "finished":
            return
        self._last_follow = time.monotonic()
        position = pending[0]
        if position is None:
            self._animator.show_total()
        else:
            self._animator.follow(position)

    def _flush_follow(self) -> None:
        """Draw a waiting mouse move now."""
        if self._follow_timer.isActive():
            self._follow_timer.stop()
            self._apply_follow()

    def _cancel_follow(self) -> None:
        self._follow_timer.stop()
        self._pending_follow = None

    def _sweep_failed(self, generation: int) -> None:
        if generation != self._animation_generation:
            return
        self.stop_area_animation()
        # Say why the button went back instead of failing silently.
        message = str(
            (self.labels or {}).get(
                "animation_failed", "The animation could not start for this integral."
            )
        )
        self.axes.text(
            0.5,
            0.98,
            message,
            transform=self.axes.transAxes,
            ha="center",
            va="top",
            color=(self.theme or {}).get("danger", "tab:red"),
        )
        self.canvas.draw_idle()

    def _set_animation_state(self, state: str) -> None:
        if state != self.animation_state:
            self.animation_state = state
            self.animation_state_changed.emit(state)


__all__ = ["QtPlotWidget"]
