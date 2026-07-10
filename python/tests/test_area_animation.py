import math
import os
import unittest
from itertools import pairwise
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from i18n import ui_text
from matplotlib.backend_bases import MouseButton, MouseEvent
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication
from qt_area_animation import FRAMES, SPEEDS, area_at, format_running, format_speed, sweep_data
from qt_integral_tab import IntegralTab
from qt_plot import QtPlotWidget
from test_qt_integral_tab import FakeMathEditorPanel, run_synchronously


def _wait_for_workers():
    QThreadPool.globalInstance().waitForDone(10000)
    for _ in range(5):
        QApplication.processEvents()


class SweepDataTests(unittest.TestCase):
    def test_running_total_starts_at_zero_and_ends_at_the_result(self):
        data = sweep_data("x**2", 0.0, 1.0, 1 / 3)
        running = data["running"]
        self.assertEqual(len(running), FRAMES + 1)
        self.assertEqual(len(data["positions"]), FRAMES + 1)
        self.assertEqual(running[0], 0.0)
        self.assertEqual(running[-1], 1 / 3)
        self.assertTrue(all(later >= earlier for earlier, later in pairwise(running)))
        # Halfway, the area under x^2 is (1/2)^3 / 3.
        self.assertAlmostEqual(running[FRAMES // 2], 0.5**3 / 3, places=9)

    def test_area_below_the_axis_is_subtracted(self):
        # sin(x) on [0, 2π]: the total climbs to 2 at π, then falls back to 0.
        data = sweep_data("sin(x)", 0.0, 2 * math.pi, 0.0)
        running = data["running"]
        self.assertAlmostEqual(max(running), 2.0, places=6)
        self.assertAlmostEqual(running[FRAMES // 2], 2.0, places=6)
        self.assertEqual(running[-1], 0.0)

    def test_reversed_limits_sweep_right_to_left_with_the_sign_of_the_result(self):
        data = sweep_data("x**2", 1.0, 0.0, -1 / 3)
        self.assertEqual(data["positions"][0], 1.0)
        self.assertEqual(data["positions"][-1], 0.0)
        running = data["running"]
        self.assertTrue(all(later <= earlier for earlier, later in pairwise(running)))
        self.assertEqual(running[-1], -1 / 3)

    def test_integrable_endpoint_singularity_counts_smoothly(self):
        # 1/sqrt(x) is infinite at 0, but its area up to t is 2*sqrt(t).
        data = sweep_data("1/sqrt(x)", 0.0, 1.0, 2.0)
        for index in (1, FRAMES // 4, FRAMES // 2):
            self.assertAlmostEqual(
                data["running"][index], 2 * math.sqrt(data["positions"][index]), places=6
            )
        self.assertEqual(data["running"][-1], 2.0)

    def test_needs_finite_different_limits_and_a_finite_result(self):
        for start, end, total in ((0.0, math.inf, 1.0), (1.0, 1.0, 0.0), (0.0, 1.0, math.nan)):
            with self.subTest(start=start, end=end, total=total), self.assertRaises(ValueError):
                sweep_data("x", start, end, total)

    def test_area_up_to_any_position_matches_the_integral(self):
        data = sweep_data("x**2", 0.0, 1.0, 1 / 3)
        for position in (0.0123, 0.5, 0.537, 0.99):
            used, area = area_at(data, position)
            self.assertEqual(used, position)
            self.assertAlmostEqual(area, position**3 / 3, places=7)
        self.assertEqual(area_at(data, 1.0), (1.0, 1 / 3))
        # Outside the limits the line stops at the nearest limit.
        self.assertEqual(area_at(data, 2.5), (1.0, 1 / 3))
        self.assertEqual(area_at(data, -1.0), (0.0, 0.0))

    def test_area_up_to_a_position_meets_every_frame_and_keeps_the_sweep_direction(self):
        data = sweep_data("sin(x)", 0.0, 2 * math.pi, 0.0)
        for frame in (1, 40, 75, 149):
            self.assertAlmostEqual(
                area_at(data, data["positions"][frame])[1], data["running"][frame], places=12
            )
        # Just either side of a frame the area hardly changes.
        middle = data["positions"][75]
        self.assertAlmostEqual(
            area_at(data, middle - 1e-9)[1], area_at(data, middle + 1e-9)[1], places=8
        )
        reverse = sweep_data("x**2", 1.0, 0.0, -1 / 3)
        self.assertAlmostEqual(area_at(reverse, 0.5)[1], -(1 - 0.5**3) / 3, places=7)
        self.assertEqual(area_at(reverse, 1.0), (1.0, 0.0))

    def test_running_total_shows_its_sign(self):
        self.assertEqual(format_running(0.25), "+0.25")
        self.assertEqual(format_running(-1.5), "-1.5")
        self.assertEqual(format_running(1e-16), "+0")


class PlotAnimationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.plot = QtPlotWidget()
        self.addCleanup(self.plot.deleteLater)
        self.states = []
        self.plot.animation_state_changed.connect(self.states.append)
        # The tests step the sweep themselves; the real timer must not add steps.
        self.plot._animator.timer.setInterval(10**6)

    def _texts(self):
        return [text.get_text() for text in self.plot.axes.texts]

    def _move_mouse(self, xdata, buttons=None):
        # Like the Qt canvas: a move reports held buttons in ``buttons``.
        x, y = self.plot.axes.transData.transform((xdata, 0.1))
        event = MouseEvent("motion_notify_event", self.plot.canvas, x, y, buttons=buttons)
        self.plot.canvas.callbacks.process("motion_notify_event", event)
        self.plot._flush_follow()

    def _move_mouse_off_the_graph(self):
        event = MouseEvent("motion_notify_event", self.plot.canvas, 1, 1)
        self.assertIsNone(event.inaxes)
        self.plot.canvas.callbacks.process("motion_notify_event", event)
        self.plot._flush_follow()

    def test_quick_mouse_moves_are_drawn_at_most_about_30_times_a_second(self):
        self.plot.plot_function("x**2", 0.0, 1.0)
        self._play_to_the_end(1 / 3)
        animator = self.plot._animator
        followed = []
        real_follow = animator.follow
        animator.follow = lambda x: (followed.append(x), real_follow(x))
        for xdata in (0.2, 0.3, 0.4, 0.5):
            x, y = self.plot.axes.transData.transform((xdata, 0.1))
            event = MouseEvent("motion_notify_event", self.plot.canvas, x, y)
            self.plot.canvas.callbacks.process("motion_notify_event", event)
        # The first move is drawn at once; the rest wait and only the last counts.
        self.assertEqual(len(followed), 1)
        self.assertAlmostEqual(followed[0], 0.2, places=6)
        self.plot._flush_follow()
        self.assertEqual(len(followed), 2)
        self.assertAlmostEqual(followed[-1], 0.5, places=6)
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.5, places=6)

    def test_an_animation_that_cannot_start_says_so(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("x**2", 0.0, 1.0)

        def broken(*_args):
            raise ValueError("no sweep")

        with patch("qt_plot.sweep_data", broken):
            self.plot.play_area_animation(1 / 3)
            _wait_for_workers()
        self.assertEqual(self.states, ["playing", "idle"])
        self.assertIn("The animation could not start for this integral.", self._texts())
        # The usual graph is back underneath the note.
        self.assertTrue(self.plot.axes.lines)

    def _play_to_the_end(self, total):
        self.plot.play_area_animation(total)
        _wait_for_workers()
        animator = self.plot._animator
        self.assertTrue(animator.playing)
        while animator.playing:
            animator.step()

    def test_only_a_drawn_definite_graph_can_be_animated(self):
        self.assertFalse(self.plot.has_plot())
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.assertTrue(self.plot.has_plot())
        self.plot.plot_function("exp(-x)", 0.0, math.inf)
        # The graph is drawn, but an infinite limit cannot be swept to the end.
        self.assertTrue(self.plot.axes.lines)
        self.assertFalse(self.plot.has_plot())
        self.plot.play_area_animation(1.0)
        self.assertEqual(self.plot.animation_state, "idle")

    def test_sweep_plays_to_the_result_and_stop_restores_the_graph(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("x**2", 0.0, 1.0)
        self._play_to_the_end(1 / 3)
        self.assertEqual(self.states, ["playing", "finished"])
        self.assertIn("Total: 0.3333333333", self._texts())
        self.assertEqual(
            self.plot._animator._hint_text.get_text().splitlines(),
            [
                "This total is the value of the integral",
                "Move the mouse over the graph to move the line",
            ],
        )
        # One shape per colour, drawn again each frame, so no seams between frames.
        self.assertLessEqual(len(self.plot._animator._fills), 2)
        # The sweep fills the area itself, so the usual shading is not drawn under it.
        legend = [text.get_text() for text in self.plot.axes.get_legend().get_texts()]
        self.assertNotIn("Positive area", legend)

        self.plot.stop_area_animation()
        self.assertEqual(self.plot.animation_state, "idle")
        self.assertNotIn("Total: 0.3333333333", self._texts())
        legend = [text.get_text() for text in self.plot.axes.get_legend().get_texts()]
        self.assertIn("Positive area", legend)

    def test_hint_says_whether_area_is_added_or_subtracted(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("sin(x)", 0.0, 2 * math.pi)
        self.plot.play_area_animation(0.0)
        _wait_for_workers()
        animator = self.plot._animator
        hints = set()
        while animator.playing:
            animator.step()
            hints.add(animator._hint_text.get_text() if animator._hint_text is not None else "")
        self.assertIn("Curve above the x-axis: adding", hints)
        self.assertIn("Curve below the x-axis: subtracting", hints)

    def test_after_the_sweep_the_line_follows_the_mouse(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("x**2", 0.0, 1.0)
        self._play_to_the_end(1 / 3)
        animator = self.plot._animator
        self._move_mouse(0.5)
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.5, places=6)
        self.assertEqual(animator._total_text.get_text(), "Area so far: +0.0416667")
        self.assertEqual(animator._hint_text.get_text(), "From x = 0 to x = 0.5")
        self.assertLessEqual(len(animator._fills), 2)
        # Past the upper limit the line stops at the limit.
        right = self.plot.axes.get_xlim()[1]
        self._move_mouse(1.0 + 0.5 * (right - 1.0))
        self.assertEqual(animator._line.get_xdata()[0], 1.0)
        self.assertEqual(animator._total_text.get_text(), "Area so far: +0.333333")
        # Off the graph, the whole area and the integral's value come back.
        self._move_mouse_off_the_graph()
        self.assertIn("Total: 0.3333333333", self._texts())
        self.assertEqual(animator._line.get_xdata()[0], 1.0)
        self.assertEqual(self.plot.animation_state, "finished")

    def test_the_mouse_waits_for_the_sweep_and_leaves_pan_and_zoom_alone(self):
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.play_area_animation(1 / 3)
        _wait_for_workers()
        animator = self.plot._animator
        for _ in range(30):
            animator.step()
        during = animator._line.get_xdata()[0]
        self._move_mouse(0.9)
        self.assertEqual(animator._line.get_xdata()[0], during)
        while animator.playing:
            animator.step()
        # A plain drag moves the line too.
        self._move_mouse(0.25, buttons={MouseButton.LEFT})
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.25, places=6)
        # With the pan tool on, a drag moves the graph, not the line.
        self.plot.toolbar.pan()
        self.addCleanup(lambda: self.plot.toolbar.mode and self.plot.toolbar.pan())
        self._move_mouse(0.5, buttons={MouseButton.LEFT})
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.25, places=6)
        # Without a button held, the line follows even with the tool on.
        self._move_mouse(0.75)
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.75, places=6)
        self.plot.toolbar.pan()
        # Once stopped, the usual graph is back and the mouse changes nothing.
        self.plot.stop_area_animation()
        self._move_mouse(0.5)
        self.assertIsNone(animator._line)
        self.assertEqual(self.plot.animation_state, "idle")

    def _steps_to_the_end(self):
        animator, steps = self.plot._animator, 0
        while animator.playing:
            animator.step()
            steps += 1
        return steps

    def test_speed_sets_how_long_the_sweep_takes(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("x**2", 0.0, 1.0)
        for speed, steps in ((0.2, 750), (1.0, 150), (2.5, 60), (10.0, 15)):
            with self.subTest(speed=speed):
                self.plot.set_animation_speed(speed)
                self.plot.play_area_animation(1 / 3)
                _wait_for_workers()
                self.assertEqual(self._steps_to_the_end(), steps)
                self.assertIn("Total: 0.3333333333", self._texts())
        # The slider's range is the limit.
        self.plot.set_animation_speed(50)
        self.assertEqual(self.plot._animator.speed, 10.0)
        self.plot.set_animation_speed(0.01)
        self.assertEqual(self.plot._animator.speed, 0.2)

    def test_a_slow_sweep_still_counts_the_right_area(self):
        self.plot.set_labels(ui_text("English"))
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.set_animation_speed(0.2)
        self.plot.play_area_animation(1 / 3)
        _wait_for_workers()
        animator = self.plot._animator
        for _ in range(375):
            animator.step()
        self.assertAlmostEqual(animator._line.get_xdata()[0], 0.5)
        self.assertEqual(animator._total_text.get_text(), "Area so far: +0.0416667")

    def test_speed_can_change_during_a_sweep(self):
        self.plot.plot_function("x**2", 0.0, 1.0)
        self.plot.play_area_animation(1 / 3)
        _wait_for_workers()
        animator = self.plot._animator
        for _ in range(75):
            animator.step()
        self.assertAlmostEqual(animator.progress, 0.5)
        self.plot.set_animation_speed(10)
        # The other half at ten times the speed: 75 / 10 steps.
        self.assertEqual(self._steps_to_the_end(), 8)
        self.assertEqual(self.plot.animation_state, "finished")

    def test_chinese_labels_are_used(self):
        self.plot.set_labels(ui_text("中文（简体）"))
        self.plot.plot_function("x", 0.0, 2.0)
        self._play_to_the_end(2.0)
        self.assertIn("总和：2", self._texts())
        self._move_mouse(1.0)
        self.assertEqual(self.plot._animator._hint_text.get_text(), "从 x = 0 到 x = 1")

    def test_a_new_graph_or_clear_stops_the_animation(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self.plot.play_area_animation(0.5)
        _wait_for_workers()
        self.assertEqual(self.plot.animation_state, "playing")
        self.plot.plot_function("x**3", 0.0, 1.0)
        self.assertEqual(self.plot.animation_state, "idle")
        self.assertFalse(self.plot._animator.playing)

        self.plot.play_area_animation(0.25)
        _wait_for_workers()
        self.plot.clear()
        self.assertEqual(self.plot.animation_state, "idle")
        self.assertFalse(self.plot.has_plot())

    def test_a_late_result_after_stop_is_ignored(self):
        self.plot.plot_function("x", 0.0, 1.0)
        with patch("qt_plot.run_in_background") as background:
            self.plot.play_area_animation(0.5)
        on_result = background.call_args.kwargs["on_result"]
        self.plot.stop_area_animation()
        on_result(sweep_data("x", 0.0, 1.0, 0.5))
        self.assertFalse(self.plot._animator.playing)
        self.assertEqual(self.plot.animation_state, "idle")


class CalculatorAnimationButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        patcher = patch("qt_integral_tab.run_in_background", run_synchronously)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tab = IntegralTab(panel_factory=FakeMathEditorPanel)
        self.addCleanup(self.tab.deleteLater)
        # The main window shows the button once the graph is drawn.
        self.tab.plot_requested.connect(lambda *_args: self.tab.set_animation_available(True))
        self.tab.plot_clear_requested.connect(lambda: self.tab.set_animation_available(False))

    def calculate(self, function, lower="", upper=""):
        import symbolic_methods

        self.tab.set_function_text(function)
        self.tab.lower.set_text(lower)
        self.tab.upper.set_text(upper)
        real = symbolic_methods.compute_tab1_result
        with patch(
            "qt_integral_tab.compute_tab1_result",
            side_effect=lambda func, lo, hi, **_kwargs: real(func, lo, hi, timeout=0),
        ):
            self.tab.calculate()

    def test_button_is_hidden_until_a_definite_integral_is_calculated(self):
        self.assertTrue(self.tab.animation_button.isHidden())
        self.calculate("x^2", "0", "1")
        self.assertFalse(self.tab.animation_button.isHidden())
        self.assertAlmostEqual(self.tab.animation_total, 1 / 3)
        self.assertEqual(self.tab.animation_button.text(), "▶ Show Animation")

    def test_button_hides_for_results_without_a_value(self):
        self.calculate("x^2", "0", "1")
        self.calculate("sin(x)")
        self.assertTrue(self.tab.animation_button.isHidden())
        self.calculate("1/x", "0", "1")
        self.assertIsNone(self.tab.animation_total)
        self.assertTrue(self.tab.animation_button.isHidden())

    def test_numerical_results_can_be_animated(self):
        self.tab.set_method("Adaptive Simpson")
        self.tab.set_function_text("sin(x)")
        self.tab.lower.set_text("0")
        self.tab.upper.set_text("pi")
        self.tab.calculate()
        self.assertFalse(self.tab.animation_button.isHidden())
        self.assertAlmostEqual(self.tab.animation_total, 2.0, places=8)

    def test_speed_slider_shows_with_the_button_and_runs_from_0_2_to_10(self):
        speeds = []
        self.tab.animation_speed_changed.connect(speeds.append)
        self.assertTrue(self.tab.speed_panel.isHidden())
        self.calculate("x^2", "0", "1")
        self.assertFalse(self.tab.speed_panel.isHidden())
        self.assertEqual(self.tab.animation_speed, 1.0)
        self.assertEqual(self.tab.speed_value.text(), "1×")
        slider = self.tab.speed_slider
        slider.setValue(slider.minimum())
        self.assertEqual((self.tab.animation_speed, self.tab.speed_value.text()), (0.2, "0.2×"))
        slider.setValue(slider.maximum())
        self.assertEqual((self.tab.animation_speed, self.tab.speed_value.text()), (10.0, "10×"))
        self.tab.set_animation_speed(3.2)
        self.assertEqual(self.tab.animation_speed, 3.0)
        self.assertEqual(speeds, [0.2, 10.0, 3.0])
        self.assertEqual(self.tab.speed_label.text(), "Speed:")
        self.tab.set_language(ui_text("中文（简体）"))
        self.assertEqual(self.tab.speed_label.text(), "速度：")
        # Results without a value hide the slider with the button.
        self.calculate("sin(x)")
        self.assertTrue(self.tab.speed_panel.isHidden())

    def test_offered_speeds_run_from_a_fifth_to_ten_times(self):
        self.assertEqual((SPEEDS[0], SPEEDS[-1]), (0.2, 10.0))
        self.assertIn(1.0, SPEEDS)
        self.assertEqual(list(SPEEDS), sorted(SPEEDS))
        self.assertEqual(
            [format_speed(s) for s in (0.2, 1.0, 1.25, 10.0)], ["0.2×", "1×", "1.25×", "10×"]
        )

    def test_button_follows_the_animation_and_the_language(self):
        requests, stops = [], []
        self.tab.animation_requested.connect(lambda: requests.append(True))
        self.tab.animation_stop_requested.connect(lambda: stops.append(True))
        self.calculate("x^2", "0", "1")
        self.tab.animation_button.click()
        self.assertEqual(requests, [True])
        self.tab.set_animation_state("playing")
        self.assertEqual(self.tab.animation_button.text(), "■ Stop")
        self.tab.set_animation_state("finished")
        self.assertEqual(self.tab.animation_button.text(), "↻ Replay")
        self.tab.set_language(ui_text("中文（简体）"))
        self.assertEqual(self.tab.animation_button.text(), "↻ 重新演示")
        self.tab.set_animation_state("idle")
        self.assertEqual(self.tab.animation_button.text(), "▶ 演示面积计算")
        # A new calculation stops an animation that is still on the graph.
        self.tab.set_animation_state("finished")
        self.calculate("x", "0", "2")
        self.assertEqual(stops, [True])


if __name__ == "__main__":
    unittest.main()
