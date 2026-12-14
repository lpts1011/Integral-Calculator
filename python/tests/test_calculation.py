import math
import unittest

import examples
import qt_main_window
from calculation import (
    auto_result,
    build_record,
    choose_path,
    exact_attempt,
    numerical_fallback_result,
    plot_request,
    read_context,
    run_numerical,
)
from parameter_utils import display_function_with_parameters, resolve_function_text
from result_presenter import build_result_summary


def ctx(func="x^2", lower="0", upper="1", params=""):
    return read_context(func, params, lower, upper)


class CalculationTests(unittest.TestCase):
    def test_read_context_matches_tab(self):
        context = read_context(" a*x ", "a=2", "0", "1")
        self.assertEqual(context["resolved_func"], resolve_function_text("a*x", "a=2"))
        self.assertEqual(context["shown_func"], display_function_with_parameters("a*x", "a=2"))
        self.assertEqual(context["input_func"], "a*x")

    def test_choose_path(self):
        self.assertEqual(choose_path("Simpson", ctx("x", "0", "1")), "numerical")
        self.assertEqual(choose_path("Auto", ctx("x", "0", "inf")), "improper")
        self.assertEqual(choose_path("Auto", ctx("x", "0", "1")), "exact")
        self.assertEqual(choose_path("Auto", ctx("x", "", "")), "exact")

    def test_exact_record_x_squared(self):
        context = ctx("x^2", "0", "1")
        record = build_record("exact", exact_attempt(context, timeout=None), context)
        self.assertEqual(record["type"], "definite")
        self.assertAlmostEqual(record["numeric_value"], 1 / 3)
        self.assertEqual(build_result_summary(record)["exact"]["latex"], r"\frac{1}{3}")
        self.assertEqual(
            plot_request("exact", exact_attempt(context, timeout=None), context)[1:3], (0.0, 1.0)
        )

    def test_indefinite_record(self):
        context = ctx("sin(x)", "", "")
        result = exact_attempt(context, timeout=None)
        record = build_record("exact", result, context)
        self.assertEqual(record["type"], "indefinite")
        self.assertIn("+ C", record["display_value"])
        self.assertIsNone(plot_request("exact", result, context))

    def test_improper_record(self):
        context = ctx("1/x^2", "1", "inf")
        record = build_record("improper", exact_attempt(context, timeout=None), context)
        self.assertEqual(record["type"], "improper")
        self.assertEqual(record["raw_type"], "exact")
        self.assertIsNone(record["numeric_value"])

    def test_fallback_record_shape(self):
        context = ctx("exp(-x^2)", "0", "1")
        result = numerical_fallback_result(context, "exact")
        record = build_record("exact", result, context)
        self.assertAlmostEqual(record["numeric_value"], 0.746824132812427)
        self.assertEqual(record["raw_type"], "unevaluated")
        improper = numerical_fallback_result(ctx("exp(-x^2)", "0", "inf"), "improper")
        self.assertEqual(improper["type"], "unevaluated")

    def test_numerical_record(self):
        context = ctx("sin(20*x)", "0", "pi")
        result = run_numerical("Adaptive Simpson", context)
        record = build_record("numerical", result, context)
        self.assertEqual(record["method"], "Adaptive Simpson")
        self.assertAlmostEqual(float(record["raw"]), 0, places=6)
        self.assertTrue(math.isfinite(plot_request("numerical", result, context)[1]))

    def test_examples_moved(self):
        self.assertIs(qt_main_window.EXAMPLES, examples.EXAMPLES)
        self.assertEqual(len(examples.EXAMPLES), 5)


if __name__ == "__main__":
    unittest.main()


def auto_value(func, lower, upper):
    """The value Auto shows for a definite integral, through the shared flow."""
    context = ctx(func, lower, upper)
    path = choose_path("Auto", context)
    record = build_record(path, auto_result(path, context, timeout=None), context)
    return record["numeric_value"], record


class RealOddRootTests(unittest.TestCase):
    """An odd root of a negative number is the real root: the cube root of -8 is -2."""

    def test_cube_root_of_negative_inside_cube_root(self):
        value, _record = auto_value("(x^(1/3)-1)^(1/3)", "0", "1")
        self.assertAlmostEqual(value, -81 / 140, places=8)

    def test_cube_root_on_negative_interval_is_real(self):
        value, record = auto_value("x^(1/3)", "-1", "0")
        self.assertAlmostEqual(value, -0.75, places=10)
        self.assertNotIn("I", str(record["raw"]))
        self.assertNotIn("(-1)", str(record["raw"]))

    def test_even_numerator_odd_root(self):
        value, _record = auto_value("x^(2/3)", "-1", "0")
        self.assertAlmostEqual(value, 0.6, places=10)

    def test_cube_root_across_zero(self):
        value, _record = auto_value("x^(1/3)", "-1", "8")
        self.assertAlmostEqual(value, 0.75 * 16 - 0.75, places=8)

    def test_negative_odd_root_exponent(self):
        value, _record = auto_value("x^(-1/3)", "-8", "-1")
        self.assertAlmostEqual(value, -1.5 * (4 - 1), places=8)

    def test_constant_cube_root(self):
        value, _record = auto_value("(-8)^(1/3)", "0", "1")
        self.assertAlmostEqual(value, -2.0, places=10)

    def test_numerical_method_uses_real_root(self):
        context = ctx("x^(1/3)", "-1", "0")
        _inputs, (value, _error, _segments) = run_numerical("Adaptive Gauss-Kronrod", context)
        self.assertAlmostEqual(value, -0.75, places=6)

    def test_nonnegative_bases_are_unchanged(self):
        for func, lower, upper in [("x^(1/3)", "0", "1"), ("(x+1)^(1/3)", "0", "2")]:
            context = ctx(func, lower, upper)
            self.assertEqual(context["resolved_func"], resolve_function_text(func, ""))
        value, _record = auto_value("x^(1/3)", "0", "1")
        self.assertAlmostEqual(value, 0.75, places=10)

    def test_indefinite_is_unchanged(self):
        context = ctx("x^(1/3)", "", "")
        self.assertEqual(context["resolved_func"], resolve_function_text("x^(1/3)", ""))

    def test_square_root_of_negative_still_fails(self):
        context = ctx("sqrt(x)", "-1", "0")
        self.assertEqual(context["resolved_func"], resolve_function_text("sqrt(x)", ""))
