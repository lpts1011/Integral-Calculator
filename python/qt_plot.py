"""QtAgg container for the calculator's existing plot implementation."""

from __future__ import annotations

import math
import time
from typing import Any

from matplotlib.backend_tools import Cursors
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from plot_utils import clear_plot, plot_embedded
from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget
from qt_area_animation import AreaSweepAnimator, labels_from, sweep_data
from qt_async import run_in_background
from theme_utils import apply_plot_theme

FOLLOW_INTERVAL_MS = 33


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


class QtPlotWidget(QWidget):
    """Embed the existing calculator plot in a Qt widget."""

    # "idle", "playing" or "finished": the area animation's state.
    animation_state_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None, theme: dict[str, str] | None = None):
        super().__init__(parent)
        self.figure = Figure(figsize=(8, 5.2), dpi=100)
        self.axes = self.figure.add_subplot(111)
        self.ax = self.axes
        self.canvas = _PlotCanvas(self.figure)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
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
        self.canvas.mpl_connect("motion_notify_event", self._mouse_moved)
        self.canvas.mpl_connect("axes_leave_event", self._mouse_left)
        self.canvas.mpl_connect("figure_leave_event", self._mouse_left)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas, stretch=1)
        layout.addWidget(self.toolbar)
        if theme:
            apply_plot_theme(self.figure, self.axes, theme)
        self.clear()

    def set_theme(self, theme: dict[str, str] | None) -> None:
        self.theme = theme
        self._animator.theme = theme or {}
        if theme:
            apply_plot_theme(self.figure, self.axes, theme)
        self.canvas.draw_idle()

    def set_labels(self, text: dict[str, object]) -> None:
        """Use translated graph labels from the interface text."""
        self.labels = dict(text)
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
        try:
            self._plotted = plot_embedded(
                function,
                lower,
                upper,
                self.axes,
                self.canvas,
                self.theme,
                split_points=points,
                visible_limits=visible_limits,
                labels=self.labels,
            )
            self.axes.callbacks.connect("xlim_changed", self._zoom_changed)
            self._draw_rule_overlay()
        finally:
            self._rendering = False
            self._zoom_timer.stop()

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

    def _mouse_moved(self, event) -> None:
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
