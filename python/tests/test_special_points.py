"""Holes, jumps and integrable singularities inside the interval, and the check of exact values."""

import math
import unittest

import calculation
import symbolic_methods
from complex_mode_info import rule_shapes, step_preview
from parser_utils import evaluate_symbolic_function
from special_points import special_points


def auto(function, lower, upper):
    context = calculation.read_context(function, "", lower, upper)
    path = calculation.choose_path("Auto", context)
    result = calculation.auto_result(path, context, timeout=None)
    return calculation.build_record(path, result, context)


def value_of(record):
    if record["raw_type"] == "exact" and record.get("numeric_value") is None:
        return float(calculation._parse_answer(str(record["raw"])).evalf())
    return float(record["numeric_value"])


def numerical(method, function, lower, upper):
    context = calculation.read_context(function, "", lower, upper)
    return calculation.build_record(
        "numerical", calculation.run_numerical(method, context), context
    )


class SpecialPointTests(unittest.TestCase):
    def points(self, text, lower=-1.0, upper=1.0):
        return special_points(evaluate_symbolic_function(text), lower, upper)

    def test_a_hole_has_equal_limits(self):
        (point,) = self.points("x/sin(x)")
        self.assertEqual((point.x, point.kind), (0.0, "bounded"))
        self.assertAlmostEqual(point.left, 1.0, places=12)
        self.assertAlmostEqual(point.right, 1.0, places=12)

    def test_a_jump_has_two_limits(self):
        (point,) = self.points("1/(1+exp(1/x))")
        self.assertAlmostEqual(point.left, 1.0, places=12)
        self.assertAlmostEqual(point.right, 0.0, places=12)

    def test_cancellation_near_the_point_keeps_the_limit(self):
        (point,) = self.points("(x-sin(x))/x^3")
        self.assertAlmostEqual(point.right, 1 / 6, places=9)

    def test_integrable_and_decimal_points(self):
        self.assertEqual([p.kind for p in self.points("cos(x)/sqrt(abs(x))")], ["integrable"])
        self.assertEqual([p.kind for p in self.points("log(abs(x))*cos(x)")], ["integrable"])
        (point,) = self.points("(x-0.3)/sin(x-0.3)")
        self.assertAlmostEqual(point.x, 0.3)
        self.assertEqual(point.kind, "bounded")

    def test_poles_and_undefined_sides_are_refused(self):
        for text in ("1/x", "1/x^2", "cos(x)/x", "gamma(x)", "log(x)/(x-1/2)"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.points(text)

    def test_a_smooth_function_has_none(self):
        self.assertEqual(self.points("exp(x)*sin(x)"), ())
        self.assertEqual(self.points("abs(x)"), ())


class AutoAcrossPointsTests(unittest.TestCase):
    def test_convergent_integrals_are_not_refused(self):
        si = 0.946083070367183
        cases = [
            ("x/sin(x)", "-1", "1", 2.119525586697),
            ("tan(x)/x", "-1", "1", 2.298302461047),
            ("atan(x)/x", "-1", "1", 2 * 0.9159655941772190),
            ("x/(exp(x)-1)", "-1", "1", 2.055009268224),
            ("sin(x)^2/x", "-1", "1", 0.0),
            ("sin(x)/x", "-1", "1", 2 * si),
            ("1/(1+exp(1/x))", "-1", "1", 1.0),
            ("log(abs(x))*cos(x)", "-1", "1", -2 * si),
            ("1/sqrt(abs(x))", "-1", "1", 4.0),
            ("x/sqrt(abs(x))", "-1", "2", (2 * math.sqrt(8) - 2) / 3),
        ]
        for text, lower, upper, expected in cases:
            with self.subTest(text=text):
                self.assertAlmostEqual(value_of(auto(text, lower, upper)), expected, places=7)

    def test_an_infinite_interval_with_a_hole(self):
        self.assertAlmostEqual(value_of(auto("x/sinh(x)", "-inf", "inf")), math.pi**2 / 2, places=7)

    def test_poles_still_diverge(self):
        for text, lower, upper in (
            ("1/x^2", "-1", "1"),
            ("gamma(x)", "-1/2", "1/2"),
            ("gamma(x)", "-5/2", "1"),
            ("gamma(x)", "0", "1"),
        ):
            with self.subTest(text=text):
                self.assertEqual(auto(text, lower, upper)["display_value"], "Divergent")

    def test_wrong_closed_forms_are_replaced(self):
        cases = [
            ("1/sqrt(abs(x-1))", "0", "2", 4.0),
            ("cos(x)/sqrt(abs(x))", "-1", "-1/2", 0.4297833999),
            ("exp(-abs(x))/sqrt(abs(x))", "-2", "1", 3.1854550184),
        ]
        for text, lower, upper, expected in cases:
            with self.subTest(text=text):
                self.assertAlmostEqual(value_of(auto(text, lower, upper)), expected, places=7)

    def test_the_check_reaches_across_an_integrable_point(self):
        expr = evaluate_symbolic_function("exp(-abs(x))/sqrt(abs(x))")
        found = symbolic_methods.contradicting_numeric_value(expr, -2.0, 1.0, -0.1981584673)
        self.assertIsNotNone(found)
        self.assertAlmostEqual(found[0], 3.1854550184, places=7)
        self.assertIsNone(
            symbolic_methods.contradicting_numeric_value(expr, -2.0, 1.0, 3.1854550184)
        )


class NumericalMethodTests(unittest.TestCase):
    def test_every_method_takes_a_hole(self):
        for method in calculation.NUMERICAL_METHODS:
            if method == "Oscillatory Quadrature":
                continue
            for lower in ("-1", "0"):
                expected = 2.119525586697 / (2 if lower == "0" else 1)
                with self.subTest(method=method, lower=lower):
                    record = numerical(method, "x/sin(x)", lower, "1")
                    self.assertAlmostEqual(record["raw"], expected, delta=2e-3)

    def test_fixed_rules_still_refuse_an_infinite_value(self):
        for text, lower in (("1/sqrt(x)", "0"), ("1/sqrt(abs(x))", "-1")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                numerical("Simpson", text, lower, "1")

    def test_preview_and_shapes_use_the_same_pieces(self):
        self.assertIn("in 2 pieces", step_preview("Simpson", "-1", "1", "", "x/sin(x)"))
        record = numerical("Trapezoidal", "x/sin(x)", "-1", "1")
        segments = [
            {**s, "diagnostics": {**s["diagnostics"], "parameters": {"intervals": 4}}}
            for s in record["segments"]
        ]
        self.assertEqual(len(segments), 2)
        self.assertEqual(len(rule_shapes("x/sin(x)", "Trapezoidal", segments).polygons), 8)


if __name__ == "__main__":
    unittest.main()
