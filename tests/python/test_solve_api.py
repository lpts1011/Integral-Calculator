"""The solver as the page calls it: answers, and antiderivatives to draw."""

import json
import math
import unittest

import solve_api
from test_line_reader import run_js


def solve(function, lower="", upper="", variable="x"):
    request = {"function": function, "lower": lower, "upper": upper, "variable": variable}
    started = solve_api.start(request)
    if "error" in started:
        return started
    result = solve_api.exact(started["context"], started["path"])
    # The page reads strict JSON.
    json.dumps(result, allow_nan=False)
    return result


class AnswerTests(unittest.TestCase):
    def test_answers(self):
        self.assertEqual(solve("x^2", "0", "1")["model"]["exact"]["latex"], r"\frac{1}{3}")
        self.assertEqual(solve("(2*t)", "0", "1", "t")["model"]["exact"]["latex"], "1")
        self.assertEqual(solve("1/x", "0", "1")["model"]["result"]["text_key"], "divergent")
        self.assertEqual(solve("e^(-x)", "0", "inf")["model"]["exact"]["latex"], "1")
        self.assertGreater(len(solve("x*e^x")["methods"][0]["steps"]), 2)

    def test_an_error_is_one_short_line(self):
        error = solve("x", "0", "1", "d")["error"]
        self.assertNotIn("\n", error)
        self.assertNotIn("Error in integration", error)

    def test_a_definite_integral_has_no_curve(self):
        self.assertIsNone(solve("x^2", "0", "1")["antiderivative"])


class AntiderivativeTests(unittest.TestCase):
    def values(self, function, points, variable="x"):
        js = solve(function, variable=variable)["antiderivative"]
        return js and run_js([[js, x, {}] for x in points])

    def test_values(self):
        first, second = self.values("x*e^x", [0, 1])
        self.assertAlmostEqual(second - first, 1)
        first, second = self.values("t^2", [0, 3], "t")
        self.assertAlmostEqual(second - first, 9)

    def test_logarithms_reach_both_sides(self):
        left = self.values("1/x", [-2, -1])
        self.assertAlmostEqual(left[1] - left[0], -math.log(2))
        middle = self.values("1/(x^2-1)", [-0.5, 0, 0.5])
        self.assertAlmostEqual(middle[2] - middle[0], -math.log(3))

    def test_a_logarithm_of_an_exponential(self):
        first, second = self.values("1/(1+e^x)", [-1, 1])
        self.assertAlmostEqual(second - first, 1)

    def test_no_curve_without_an_antiderivative(self):
        self.assertIsNone(solve_api.antiderivative("floor(x)", "(no closed-form)", "x"))
        # A slope that is wrong anywhere is refused.
        self.assertIsNone(solve_api.antiderivative("x", "x**2 + C", "x"))


if __name__ == "__main__":
    unittest.main()
