"""Graph interactions must not alter the underlying solution or integrate across poles."""

import math
import unittest

import web_api
from plot_sampling import running_area


class GraphTests(unittest.TestCase):
    def test_preview_resolves_parameters_in_limits_and_curve(self):
        request = dict(function="a*t", variable="t", parameters="a=3", lower="-1", upper="a")
        data = web_api.graph_preview(request)
        self.assertEqual(data["limits"], [-1, 3])
        self.assertAlmostEqual(data["area"], 12)
        self.assertAlmostEqual(data["ys"][550], 9)
        request["parameters"] = "a=2"
        self.assertAlmostEqual(web_api.graph_preview(request)["area"], 3)
        self.assertIsNone(web_api.graph_preview(dict(request, upper="")))

    def test_preview_preserves_real_branch_and_orientation(self):
        data = web_api.graph_preview(dict(function="x^(1/3)", lower="1", upper="-8"))
        self.assertAlmostEqual(data["area"], 11.25, places=6)
        self.assertAlmostEqual(data["ys"][50], -2)
        data = web_api.graph_preview(dict(function="1/x", lower="-1", upper="1"))
        self.assertIsNone(data["area"])

    def test_zoom_resamples_and_preserves_the_limits(self):
        plot = ["x**2", 2, -1, None]
        data = web_api.graph_data(plot, viewport=[0.1, 0.2, -0.5, 1])
        self.assertEqual(data["domain"], [0.1, 0.2])
        self.assertEqual(data["range"], [-0.5, 1])
        self.assertEqual(data["limits"], [2, -1])
        self.assertAlmostEqual(data["ys"][0], 0.01)
        self.assertAlmostEqual(data["ys"][-1], 0.04)
        self.assertGreaterEqual(len(data["xs"]), 1201)
        self.assertNotIn("sweep", data)
        for limits in [[1, 0, 0, 1], [0, 1, -1, math.inf]]:
            with self.assertRaises(ValueError):
                web_api.graph_data(plot, viewport=limits)

    def test_integrable_singularities_in_both_directions(self):
        for text, a, b, total, x, expected in (
            ("1/sqrt(x)", 0, 1, 2, 0.25, 1),
            ("1/sqrt(x)", 1, 0, -2, 0.25, -1),
            ("1/sqrt(abs(x-1))", 0, 2, 4, 1, 2),
            ("1/sqrt(abs(x-1))", 2, 0, -4, 1, -2),
            ("1/sqrt(abs(x-1))", 0, 3, 2 + 2 * math.sqrt(2), 1, 2),
            ("x^(-99/100)", 0, 1, 100, 0.5, 100 * 0.5**0.01),
            ("log(x)", 0, 1, -1, 0.5, -(1 + math.log(2)) / 2),
        ):
            with self.subTest(text=text, lower=a):
                sweep = running_area(text, a, b, total)
                pos, sums = sweep["positions"], sweep["sums"]
                self.assertEqual((sums[0], sums[-1]), (0, total))
                i = min(range(len(pos)), key=lambda i: abs(pos[i] - x))
                self.assertAlmostEqual(pos[i], x)
                self.assertAlmostEqual(sums[i], expected, places=6)

    def test_divergent_or_unreliable_area_is_not_animated(self):
        self.assertIsNone(running_area("x", 0, 1, 10))
        self.assertIsNone(running_area("exp(-x)", 0, math.inf, 1))
        data = web_api.graph_data(["1/x", -1, 1, None], total=0)
        self.assertTrue(data["svg"])
        self.assertIsNone(data.get("sweep"))
