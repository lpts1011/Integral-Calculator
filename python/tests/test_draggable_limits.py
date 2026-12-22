"""Dragging the a and b lines on the graph, with a live numerical preview."""

import math
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from complex_mode_info import Shapes
from matplotlib.backend_bases import MouseButton, MouseEvent
from plot_utils import quick_area
from PySide6.QtWidgets import QApplication
from qt_plot import RULE_GIDS, QtPlotWidget


class QuickAreaTests(unittest.TestCase):
    def test_ordinary_area(self):
        self.assertAlmostEqual(quick_area("x", 0.0, 0.5), 0.125, places=9)

    def test_reversed_limits_change_the_sign(self):
        self.assertAlmostEqual(quick_area("x^2", 1.0, 0.0), -1 / 3, places=9)

    def test_integrable_singularity(self):
        self.assertAlmostEqual(quick_area("1/sqrt(x)", 0.0, 1.0), 2.0, places=6)

    def test_pole_inside_gives_none(self):
        self.assertIsNone(quick_area("1/x", -1.0, 2.0))

    def test_undefined_function_gives_none(self):
        self.assertIsNone(quick_area("log(-2*x)", 1.0, 2.0))


class DraggableLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.plot = QtPlotWidget()
        self.plot.resize(800, 500)
        self.addCleanup(self.plot.deleteLater)
        self.dragged = []
        self.plot.limits_dragged.connect(lambda lo, hi: self.dragged.append((lo, hi)))

    def _event(self, name, xdata, button=None, buttons=None):
        x, y = self.plot.axes.transData.transform((xdata, 0.1))
        return MouseEvent(name, self.plot.canvas, x, y, button=button, buttons=buttons)

    def _press(self, xdata):
        event = self._event("button_press_event", xdata, button=MouseButton.LEFT)
        self.plot.canvas.callbacks.process("button_press_event", event)

    def _move(self, xdata):
        event = self._event("motion_notify_event", xdata, buttons={MouseButton.LEFT})
        self.plot.canvas.callbacks.process("motion_notify_event", event)
        self.plot._flush_drag()

    def _release(self, xdata):
        event = self._event("button_release_event", xdata, button=MouseButton.LEFT)
        self.plot.canvas.callbacks.process("button_release_event", event)

    def drag(self, start, end):
        self._press(start)
        self._move(end)
        self._release(end)

    def test_finite_plot_has_margin(self):
        self.plot.plot_function("x", 0.0, 1.0)
        left, right = self.plot.axes.get_xlim()
        self.assertAlmostEqual(left, -0.1)
        self.assertAlmostEqual(right, 1.1)

    def test_drag_upper_limit_emits_once(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self._press(1.0)
        self._move(0.5)
        self.assertTrue(self.plot.drag_value_text().startswith("≈ 0.125"))
        self.assertEqual(self.dragged, [])
        self._release(0.5)
        self.assertEqual(len(self.dragged), 1)
        lower, upper = self.dragged[0]
        self.assertEqual(lower, 0.0)
        self.assertAlmostEqual(upper, 0.5, delta=0.01)

    def test_dragged_past_the_other_limit_keeps_its_role(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self.drag(0.0, 1.05)
        lower, upper = self.dragged[0]
        self.assertAlmostEqual(lower, 1.05, delta=0.01)
        self.assertEqual(upper, 1.0)

    def test_press_away_from_lines_does_nothing(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self.drag(0.5, 0.7)
        self.assertEqual(self.dragged, [])
        self.assertEqual(self.plot.drag_value_text(), "")

    def test_press_without_moving_emits_nothing(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self._press(1.0)
        self._release(1.0)
        self.assertEqual(self.dragged, [])

    def test_infinite_limit_is_not_draggable(self):
        self.plot.plot_function("exp(-x)", 0.0, math.inf)
        right = self.plot.axes.get_xlim()[1]
        self.drag(right - 1e-3, right - 2.0)
        self.assertEqual(self.dragged, [])

    def test_no_drag_in_pan_mode(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self.plot.toolbar.pan()
        self.addCleanup(self.plot.toolbar.pan)
        self.drag(1.0, 0.5)
        self.assertEqual(self.dragged, [])

    def test_preview_across_pole_hides_value(self):
        self.plot.plot_function("1/x", 1.0, 2.0)
        self._press(1.0)
        self._move(-1.0)
        self.assertEqual(self.plot.drag_value_text(), "≈ —")
        self._release(-1.0)
        self.assertAlmostEqual(self.dragged[0][0], -1.0, delta=0.01)

    def test_preview_of_undefined_function_hides_value(self):
        self.plot.plot_function("log(2*x)", 1.0, 2.0)
        self.plot.preview("log(-2*x)", 1.0, 2.0)
        self.assertEqual(self.plot.drag_value_text(), "")

    def test_drag_clears_rule_overlay(self):
        self.plot.plot_function("x", 0.0, 1.0)
        self.plot.set_rule_overlay(Shapes([([0, 1, 1, 0], [0, 0, 1, 0])], ([0.5], [0.5]), "Note"))
        self.drag(1.0, 0.5)
        self.assertIsNone(self.plot._rule_overlay)
        gids = [artist.get_gid() for artist in [*self.plot.axes.patches, *self.plot.axes.texts]]
        self.assertFalse(set(gids) & set(RULE_GIDS))

    def test_finite_limit_of_an_improper_integral_is_not_draggable(self):
        self.plot.plot_function("exp(-x)", 1.0, math.inf)
        self.drag(1.0, 2.0)
        self.assertEqual(self.dragged, [])

    def test_removable_hole_mid_interval_keeps_the_value(self):
        self.assertAlmostEqual(quick_area("sin(2*x)/x", -1.0, 1.0), 3.2108259, places=5)
        self.plot.plot_function("x", -1.0, 1.0)
        self.plot.preview("sin(2*x)/x", -1.0, 1.0)
        self.assertTrue(self.plot.drag_value_text().startswith("≈ 3.21"))

    def _curve(self):
        return [line for line in self.plot.axes.lines if str(line.get_label()).startswith("f(x)")]

    def test_limit_drag_keeps_the_curve_and_moves_the_shading(self):
        self.plot.plot_function("x", 0.0, 1.0)
        curve = self._curve()
        self._press(1.0)
        self._move(0.5)
        self.assertEqual(self._curve(), curve)
        shaded = [c for c in self.plot.axes.collections if c.get_gid() == "area_positive"]
        self.assertEqual(len(shaded), 1)
        right_edge = max(path.vertices[:, 0].max() for path in shaded[0].get_paths())
        self.assertAlmostEqual(right_edge, 0.5, delta=0.01)
        bounds = sorted(
            line.get_xdata()[0] for line in self.plot.axes.lines if line.get_gid() == "bound_line"
        )
        self.assertEqual(len(bounds), 2)
        self.assertAlmostEqual(bounds[1], 0.5, delta=0.01)
        self._release(0.5)

    def test_preview_of_another_function_redraws_the_curve(self):
        self.plot.plot_function("x", 0.0, 1.0)
        curve = self._curve()
        self.plot.preview("x^2", 0.0, 1.0)
        self.assertNotEqual(self._curve(), curve)
        self.assertEqual(self.plot.drag_value_text(), "≈ 0.333333")

    def test_areas_that_cancel_show_zero(self):
        self.assertEqual(quick_area("sin(2*x)", 0.0, math.pi), 0.0)
        self.assertAlmostEqual(quick_area("1e-20*x", 0.0, 1.0) * 1e20, 0.5)


if __name__ == "__main__":
    unittest.main()
