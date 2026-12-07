import math
import os
import unittest

os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib

import calengine as np  # the app's NumPy entry point, safe on every platform

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numeric_methods import build_numeric_callable
from parser_utils import evaluate_symbolic_function
from plot_utils import improper_view_window, plot_embedded


def _window(func, lower, upper):
    return improper_view_window(
        build_numeric_callable(evaluate_symbolic_function(func)), lower, upper
    )


class ImproperGraphTests(unittest.TestCase):
    """An infinite limit used to leave the graph empty."""

    def draw(self, func, lower, upper):
        figure = Figure()
        canvas = FigureCanvasAgg(figure)
        axes = figure.add_subplot()
        drawn = plot_embedded(func, lower, upper, axes, canvas)
        return drawn, axes

    def test_both_limits_infinite_draws_a_window_around_zero(self):
        drawn, axes = self.draw("sin(x)/x", -math.inf, math.inf)
        self.assertTrue(drawn)
        left, right = axes.get_xlim()
        self.assertLess(left, -10)
        self.assertGreater(right, 10)
        self.assertTrue(math.isfinite(left) and math.isfinite(right))
        self.assertTrue(axes.lines)
        self.assertTrue(axes.collections, "the area should be shaded")
        labels = [text.get_text() for text in axes.texts]
        self.assertIn("→ ∞", labels)
        self.assertIn("−∞ ←", labels)

    def test_one_infinite_limit_starts_at_the_finite_one(self):
        drawn, axes = self.draw("exp(-x)", 0.0, math.inf)
        self.assertTrue(drawn)
        left, right = axes.get_xlim()
        self.assertLessEqual(left, 0.0)
        self.assertGreater(right, 3)
        self.assertLess(right, 20)
        self.assertEqual([text.get_text() for text in axes.texts], ["→ ∞"])

        drawn, axes = self.draw("exp(x)", -math.inf, 1.0)
        self.assertTrue(drawn)
        left, right = axes.get_xlim()
        self.assertLess(left, -3)
        self.assertGreaterEqual(right, 1.0)

    def test_window_fits_how_fast_the_function_fades(self):
        narrow = _window("exp(-x^2)", -math.inf, math.inf)
        wide = _window("sin(x)/x", -math.inf, math.inf)
        self.assertLess(narrow[1], 5)
        self.assertGreater(wide[1], 15)
        self.assertEqual(narrow[0], -narrow[1])
        # A function that never fades still gets a usable window.
        steady = _window("x", 0, math.inf)
        self.assertEqual(steady[0], 0)
        self.assertTrue(5 <= steady[1] <= 50)

    def test_a_hole_the_curve_passes_through_is_not_a_break(self):
        # sin(x)/x is 0/0 at x = 0 but tends to 1, so the line goes through.
        _drawn, axes = self.draw("sin(x)/x", -1.0, 1.0)
        x, y = axes.lines[0].get_data()
        near = (x > -0.05) & (x < 0.05)
        self.assertTrue(near.any())
        self.assertFalse(np.isnan(y[near]).any())
        self.assertAlmostEqual(float(np.max(y)), 1.0, places=6)
        # 1/x really jumps at 0, so the line still breaks there.
        _drawn, axes = self.draw("1/x", -1.0, 1.0)
        x, y = axes.lines[0].get_data()
        self.assertTrue(np.isnan(y[(x > -0.05) & (x < 0.05)]).any())
        # 1/x^2 is equally huge on both sides of 0, but it is no hole.
        _drawn, axes = self.draw("1/x^2", -1.0, 1.0)
        x, y = axes.lines[0].get_data()
        self.assertTrue(np.isnan(y[(x > -0.05) & (x < 0.05)]).any())

    def test_finite_limits_are_unchanged(self):
        self.assertEqual(_window("x", 3.0, 1.0), (1.0, 3.0))
        drawn, axes = self.draw("x^2", 0.0, 1.0)
        self.assertTrue(drawn)
        self.assertEqual(len(axes.texts), 0)


if __name__ == "__main__":
    unittest.main()
