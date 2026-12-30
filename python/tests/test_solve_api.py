"""The solver as the page calls it: answers, and antiderivatives to draw."""

import json
import math
import unittest

import solve_api
import web_api
from symbolic_service import BESIDE, MAIN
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

    def test_the_exact_answer_as_plain_text(self):
        for function, lower, upper, variable, wanted in (
            ("x^2", "0", "1", "x", "1/3"),
            ("sin(x)", "0", "pi/3", "x", "1/2"),
            ("2*t", "", "", "t", "t**2 + C"),
            ("1/x", "0", "1", "x", ""),
            ("sin(x^x)", "0", "1", "x", ""),
        ):
            plain = solve(function, lower, upper, variable)["plain"]
            self.assertEqual(plain.replace("^", "**"), wanted, function)

    def test_a_form_recognised_later_has_its_text(self):
        request = {"function": "4/(1+t^2)", "lower": "0", "upper": "1", "variable": "t"}
        context = solve_api.start(request)["context"]
        number = {"type": "definite", "numeric_value": math.pi, "error": 1e-14, "analysis": None}
        self.assertEqual(solve_api.recognize(context, number)["plain"], "pi")

    def test_an_error_is_one_short_line(self):
        error = solve("x", "0", "1", "d")["error"]
        self.assertNotIn("\n", error)
        self.assertNotIn("Error in integration", error)

    def test_a_definite_integral_has_no_curve(self):
        self.assertIsNone(solve("x^2", "0", "1")["antiderivative"])


class NumericalTests(unittest.TestCase):
    CASES = (
        ("e^x*sin(x^2)", "-(7/20)", "2*pi", ""),
        ("x*sin(3*x)", "0", "5/2", ""),
        ("1/(1+x^2)", "-1", "2", "1/10"),
        ("|x-1|", "0", "3", ""),
    )

    def test_every_method_gives_what_the_calculator_gives(self):
        found = 0
        for function, lower, upper, delta in self.CASES:
            integral = {"function": function, "lower": lower, "upper": upper, "variable": "x"}
            for method in solve_api.methods()["names"][1:]:
                with self.subTest(function=function, method=method):
                    request = {**integral, "method": method, "delta": delta}
                    started = solve_api.start(request)
                    self.assertEqual(started["path"], "numerical")
                    ours = solve_api.numerical(started["context"], method)
                    json.dumps(ours, allow_nan=False)
                    context = web_api.start(request)["context"]
                    theirs = web_api.numerical(context, method)
                    if "error" in theirs:
                        self.assertIn(ours["error"], theirs["error"])
                        continue
                    found += 1
                    self.assertEqual(ours["model"]["result"], theirs["model"]["result"])
        self.assertGreater(found, 34)

    def test_a_fixed_rule_gives_its_pieces(self):
        request = {"function": "x^2", "lower": "0", "upper": "1", "variable": "x"}
        started = solve_api.start({**request, "method": "Trapezoidal", "delta": "0.25"})
        shapes = solve_api.numerical(started["context"], "Trapezoidal")["shapes"]
        self.assertEqual(len(shapes["polygons"]), 4)
        self.assertEqual(shapes["points"][2], [0.5, 0.25])

    def test_the_comparisons(self):
        request = {"function": "sin(x)", "lower": "0", "upper": "3", "variable": "x"}
        started = solve_api.start({**request, "method": "Simpson"})
        table = solve_api.compare(started["context"], started["path"])
        json.dumps(table, allow_nan=False)
        self.assertEqual(
            {row[0] for row in table["rows"]}, set(solve_api.methods()["names"]) - {"Auto"}
        )
        self.assertTrue(all(row[4].endswith("s") for row in table["rows"]))
        started = solve_api.start(request)
        table = solve_api.compare(started["context"], started["path"])
        self.assertEqual(table["columns"][0], "Engine")
        self.assertGreaterEqual(len(table["rows"]), 2)
        self.assertEqual(table["rows"][-1][0], "Giac")
        # Giac is not connected to the browser's engine here, as when it could not be loaded.
        if MAIN is BESIDE:
            self.assertEqual(table["rows"][-1][1:3], ["", "unavailable"])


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
