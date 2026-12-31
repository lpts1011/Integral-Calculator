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
from numeric_methods import build_numeric_callable
from parameter_utils import display_function_with_parameters, resolve_function_text
from parser_utils import evaluate_symbolic_function, parse_input_to_solving
from result_presenter import build_result_summary


def ctx(func="x^2", lower="0", upper="1", params=""):
    return read_context(func, params, lower, upper)


class CalculationTests(unittest.TestCase):
    def test_assigned_parameters_in_limits(self):
        request = read_context("a*x", "a=5", "0", "a")
        self.assertEqual(request["upper"], "5")
        self.assertEqual(choose_path("Auto", request), "exact")
        self.assertEqual(request["resolved_func"], "5*x")
        request = read_context("a*x", "a=5", "a+1", "a/2")
        self.assertEqual((request["lower"], request["upper"]), ("6", "5/2"))
        for invalid in ("b", "x"):
            with self.assertRaises(ValueError):
                read_context("a*x", "a=5", "0", invalid)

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
        # The number beside an exact form is the value of that form.
        self.assertEqual(record["numeric_value"], 1.0)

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

    def test_periodic_sign_changes_between_grid_points(self):
        # Every k/400 has cosine 1. Its neighbours include the full negative half-cycle.
        context = ctx("cos(800*pi*x)^(1/3)", "0", "1")
        function = build_numeric_callable(evaluate_symbolic_function(context["resolved_func"]))
        self.assertAlmostEqual(function(1 / 800), -1)
        self.assertAlmostEqual(function(2 / 800), 1)

    def test_narrow_sign_change_in_either_direction(self):
        for form, expected in (
            ("((800*x-1)^2-1/4)^(1/3)", -1),
            ("(1/4-(800*x-1)^2)^(1/3)", 1),
        ):
            with self.subTest(form=form):
                context = ctx(form, "0", "1")
                func = build_numeric_callable(evaluate_symbolic_function(context["resolved_func"]))
                self.assertAlmostEqual(func(1 / 800), expected * 0.25 ** (1 / 3))
                self.assertAlmostEqual(func(0.0), -expected * 0.75 ** (1 / 3))

    def test_negative_base_far_beyond_a_finite_grid(self):
        context = ctx("(10000000-x)^(1/3)", "0", "inf")
        func = build_numeric_callable(evaluate_symbolic_function(context["resolved_func"]))
        self.assertAlmostEqual(func(10000008.0), -2)

    def test_reversed_limits_and_odd_denominator_in_lowest_terms(self):
        value, _record = auto_value("x^(2/6)", "0", "-1")
        self.assertAlmostEqual(value, 0.75, places=10)

    def test_real_roots_in_parameters_and_bounds(self):
        self.assertEqual(parse_input_to_solving("(-8)^(1/3)"), -2)
        self.assertEqual(parse_input_to_solving("(-32)^(-2/5)") * 4, 1)
        context = ctx("a*x", "(-8)^(1/3)", "0", "a=(-8)^(1/3)")
        result = auto_result("exact", context, timeout=None)
        self.assertAlmostEqual(result["numeric_value"], 4.0)
        with self.assertRaises(ValueError):
            parse_input_to_solving("(-8)^(1/4)")

    def test_complex_bases_and_non_rational_exponents_keep_their_branches(self):
        for text in ("(x+I)^(1/3)", "x^0.333", "x^(1/4)"):
            self.assertEqual(ctx(text, "-1", "1")["resolved_func"], resolve_function_text(text))

    def test_numerical_curve_and_history_use_the_same_function(self):
        context = ctx("(x^(1/3)-1)^(1/3)", "0", "1")
        result = run_numerical("Adaptive Gauss-Kronrod", context)
        record = build_record("numerical", result, context)
        plotted, *_ = plot_request("numerical", result, context)
        self.assertEqual(plotted, record["resolved_func"])
        self.assertAlmostEqual(float(record["raw"]), -81 / 140, places=8)
        self.assertAlmostEqual(build_numeric_callable(evaluate_symbolic_function(plotted))(0), -1)


class NestedPowerTests(unittest.TestCase):
    def test_square_root_keeps_nonnegative_magnitude(self):
        for text in ("sqrt(x^(2/3))", "(x^(2/3))^(1/2)", "sqrt((x^(1/3))^2)"):
            for lo, hi, expected in [
                ("-8", "0", 12),
                ("0", "-8", -12),
                ("-1", "1", 1.5),
                ("0", "8", 12),
            ]:
                with self.subTest(text=text, lower=lo, upper=hi):
                    value, record = auto_value(text, lo, hi)
                    self.assertAlmostEqual(value, expected)
                    self.assertEqual(record["raw_type"], "exact")

    def test_inverse_exponents_can_give_absolute_value(self):
        for q in (3, 5, 7, 9, 11):
            for p in (2, 4, -2):
                for shift in (-1, 0, 2):
                    text = f"((x-({shift}))^({p}/{q}))^({q}/{p})"
                    context = ctx(text, "-10", "10")
                    func = build_numeric_callable(
                        evaluate_symbolic_function(context["resolved_func"])
                    )
                    for value in (-8.0, -0.25, 0.5, 4.0):
                        with self.subTest(text=text, x=value):
                            self.assertAlmostEqual(func(value), abs(value - shift), places=9)

    def test_integral_signs_and_negative_exponents(self):
        for text, expected in [
            ("(x^(2/3))^(3/2)", 32),
            ("(x^(2/3))^(-1/2)", 6),
            ("(x^(1/3))^3", -32),
        ]:
            value, _ = auto_value(text, "-8", "0")
            self.assertAlmostEqual(value, expected)

    def test_real_domain_checked_before_powers_cancel(self):
        for text in ("sqrt(x)^2", "(x^(1/2))^(2/3)", "sqrt(x^2-1)^2"):
            with self.assertRaises(ValueError):
                ctx(text, "-2", "2")
        value, _ = auto_value("sqrt(x)^2", "0", "2")
        self.assertEqual(value, 2)
        with self.assertRaises(ValueError):
            parse_input_to_solving("sqrt(-8)^2")

    def test_parameters_bounds_and_graph_share_real_branch(self):
        self.assertEqual(parse_input_to_solving("sqrt((-8)^(2/3))"), 2)
        context = ctx("sqrt((x-a)^(2/q))", "0", "sqrt((-8)^(2/3))", "a=2,q=3")
        result = run_numerical("Adaptive Gauss-Kronrod", context)
        self.assertAlmostEqual(result[1][0], 0.75 * 2 ** (4 / 3), places=8)
        text, lo, hi, _ = plot_request("numerical", result, context)
        self.assertEqual((lo, hi), (0, 2))
        self.assertAlmostEqual(
            build_numeric_callable(evaluate_symbolic_function(text))(0), 2 ** (1 / 3)
        )


if __name__ == "__main__":
    unittest.main()
