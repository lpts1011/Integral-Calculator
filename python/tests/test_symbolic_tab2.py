import math
import threading
import unittest
from unittest.mock import patch

import symbolic_methods
from parser_utils import evaluate_symbolic_function
from symbolic_methods import (
    DivergenceSuspected,
    compute_general_integral,
    compute_tab1_result,
    contradicting_numeric_value,
    numerical_fallback,
)
from tab2_logic import prepare_tab2_inputs, run_numerical_integration


class SymbolicTab2Tests(unittest.TestCase):
    def test_fallback_resolves_narrow_peak_and_reversed_limits(self):
        expression = "exp(-1000000*(x-0.12345)^2)"
        for lower, upper, sign in (("0", "1", 1), ("1", "0", -1)):
            value, error = numerical_fallback(expression, lower, upper)
            self.assertAlmostEqual(value, sign * math.sqrt(math.pi) / 1000, places=11)
            self.assertLess(error, 1e-8)

    def test_fallback_handles_endpoints_piecewise_and_rejects_divergence(self):
        self.assertAlmostEqual(numerical_fallback("1/sqrt(x)", "0", "1")[0], 2.0)
        value, _ = numerical_fallback("Piecewise((1, x < 0.12345), (2, True))", "0", "1")
        self.assertAlmostEqual(value, 2 - 0.12345, places=11)
        for expression, lower, upper in (
            ("1/x", "-1", "1"),
            ("1/x", "0", "1"),
            ("1/x", "1", "inf"),
        ):
            with (
                self.subTest(expression=expression, lower=lower, upper=upper),
                self.assertRaises(ValueError),
            ):
                numerical_fallback(expression, lower, upper)
        # A divergent endpoint gets the same plain message as a divergent infinite limit.
        for upper in ("1", "inf"):
            lower = "0" if upper == "1" else "1"
            with self.subTest(upper=upper), self.assertRaisesRegex(ValueError, "may diverge"):
                numerical_fallback("1/x", lower, upper)

    def test_improper_fallback_resolves_localized_mass_in_both_directions(self):
        peak = "exp(-1000000*(x-0.12345)^2)"
        for a, b, sign in (("0", "inf", 1), ("inf", "0", -1), ("-inf", "inf", 1)):
            with self.subTest(a=a, b=b):
                value, error = numerical_fallback(peak, a, b)
                self.assertAlmostEqual(value, sign * math.sqrt(math.pi) / 1000, places=12)
                self.assertLess(error, 1e-8)
        # Reference computed after the change of variable t=1000*(x-0.12345).
        value, _ = numerical_fallback(f"{peak}/(1+x^3+x^5)", "0", "inf")
        self.assertAlmostEqual(value, 0.0017690745094359923, places=12)

    def test_fallback_obeys_cancellation_for_finite_and_infinite_limits(self):
        cancel = threading.Event()
        cancel.set()
        for upper in ("1", "inf"):
            with self.subTest(upper=upper), self.assertRaisesRegex(ValueError, "cancelled"):
                numerical_fallback("exp(-x)", "0", upper, cancel=cancel)

    def test_tab1_definite_symbolic_direct(self):
        result = compute_tab1_result("x^2", "0", "1", timeout=0)
        self.assertEqual(result["kind"], "definite")
        self.assertEqual(result["display_str"], "1/3")

    def test_tab1_indefinite_symbolic_direct(self):
        result = compute_tab1_result("sin(x)", "", "", timeout=0)
        self.assertEqual(result["kind"], "indefinite")
        self.assertTrue(result["closed_form"])

    def test_improper_integral_direct(self):
        result = compute_general_integral("exp(-x)", "0", "inf", timeout=0)
        self.assertEqual(result["type"], "exact")

    def test_wrong_closed_form_is_replaced_by_the_checked_number(self):
        # The symbolic engine gives cos(10) + 3 (about 2.16) for |sin(x)| on [0, 10].
        expected = 7 - math.cos(10 - 3 * math.pi)
        for function in ("abs(sin(x))", "sqrt(sin(x)^2)"):
            with self.subTest(function=function):
                result = compute_tab1_result(function, "0", "10", timeout=0)
                self.assertEqual(result["raw_type"], "unevaluated")
                self.assertAlmostEqual(result["numeric_value"], expected, places=7)
                self.assertTrue(result["display_str"].startswith("≈ 6.16092847"))
                self.assertIsNone(result["antiderivative"])
        shells = compute_tab1_result("x*abs(sin(x))", "0", "10", timeout=0)
        self.assertAlmostEqual(shells["numeric_value"], 29.8524176659, places=7)

    def test_wrong_closed_form_across_a_bounded_jump_is_replaced(self):
        # The symbolic engine gives 8 - 4*pi (about -4.57) for atan(tan(x)) on
        # [0, 4]. It treats pi/2 as a singular point because tan has a pole
        # there, but atan(tan(x)) only jumps from pi/2 to -pi/2.
        expected = (math.pi / 2) ** 2 / 2 + ((4 - math.pi) ** 2 - (math.pi / 2) ** 2) / 2
        for lower, upper, sign in (("0", "4", 1), ("4", "0", -1)):
            with self.subTest(lower=lower, upper=upper):
                result = compute_tab1_result("atan(tan(x))", lower, upper, timeout=0)
                self.assertEqual(result["raw_type"], "unevaluated")
                self.assertAlmostEqual(result["numeric_value"], sign * expected, places=8)
        # Bounded jumps do not hide a correct closed form: 1/(1 + tan(x)^2) is cos(x)^2.
        kept = compute_tab1_result("1/(1+tan(x)^2)", "0", "4", timeout=0)
        self.assertEqual(kept["raw_type"], "exact")
        self.assertAlmostEqual(kept["numeric_value"], 2 + math.sin(8) / 4, places=10)

    def test_divergent_integral_with_a_finite_closed_form_is_divergent(self):
        # The symbolic engine gives about 0.847 for sqrt(1 + 1/x^4) on [0, 1];
        # near 0 the integrand is about 1/x^2, so the integral diverges. For the
        # steeper x^6 and x^8 (0.9088 and 0.9350) quadrature gives up before the
        # smallest truncation, so the verdict uses the truncations before that.
        for function in ("sqrt(1+1/x^4)", "sqrt(1+1/x^6)", "sqrt(1+1/x^8)"):
            for lower, upper in (("0", "1"), ("1", "0")):
                with self.subTest(function=function, lower=lower, upper=upper):
                    result = compute_tab1_result(function, lower, upper, timeout=0)
                    self.assertEqual(result["raw_type"], "divergent")
                    self.assertIsNone(result["numeric_value"])
        expr = evaluate_symbolic_function("sqrt(1+1/x^4)")
        with self.assertRaises(DivergenceSuspected):
            contradicting_numeric_value(expr, 0.0, 1.0, 0.8472130848)

    def test_slowly_converging_integrals_are_not_called_divergent(self):
        # Even against a wrong exact value, a convergent integral's truncations
        # settle instead of growing, so the check gives no divergence verdict.
        for function, wrong in (
            ("x^(-9/10)", 3.0),
            ("1/sqrt(x)", 0.5),
            ("log(x)", 5.0),
            ("x^(-99/100)", 10.0),
        ):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                f_num = symbolic_methods.build_numeric_callable(expr)
                self.assertFalse(
                    symbolic_methods._grows_without_bound(expr, f_num, 0.0, 1.0, wrong, None)
                )

    def test_decimal_exponents_do_not_raise_internal_errors(self):
        # The symbolic engine raised "expr not of form a*x**b" for ^0.5, while
        # ^(1/2) worked; the integral is tried again with fraction exponents.
        definite = compute_tab1_result("1/(1-x^2)^0.5", "0", "1", timeout=0)
        self.assertEqual((definite["raw_type"], definite["display_str"]), ("exact", "π/2"))
        indefinite = compute_tab1_result("1/(1-x^2)^0.5", "", "", timeout=0)
        self.assertTrue(indefinite["closed_form"])
        self.assertEqual(indefinite["raw_result"], "asin(x)")
        self.assertEqual(
            compute_general_integral("1/(1-x^2)^0.5", "0", "1", timeout=0)["type"], "exact"
        )
        # An internal error that fraction exponents do not cure leaves the integral
        # unevaluated, so the numerical engine answers instead of an error box.
        with patch.object(symbolic_methods, "integrate", side_effect=ValueError("internal")):
            expr = evaluate_symbolic_function("x^0.5")
            self.assertIsInstance(
                symbolic_methods.safe_integrate(expr, symbolic_methods.x_sym),
                symbolic_methods.Integral,
            )
        fallback = compute_tab1_result("x^0.5", "0", "1", timeout=0)
        self.assertAlmostEqual(fallback["numeric_value"], 2 / 3, places=12)

    def test_integrable_endpoint_singularities_keep_their_closed_form(self):
        for function, display in (("1/sqrt(x)", "2"), ("log(x)", "-1"), ("x^(-9/10)", "10")):
            with self.subTest(function=function):
                result = compute_tab1_result(function, "0", "1", timeout=0)
                self.assertEqual((result["raw_type"], result["display_str"]), ("exact", display))
        # The numerical rules cannot finish sin(1/x) near 0, but it converges.
        oscillating = compute_tab1_result("sin(1/x)", "0", "1", timeout=0)
        self.assertEqual(oscillating["raw_type"], "exact")
        self.assertAlmostEqual(oscillating["numeric_value"], 0.5040670619, places=9)

    def test_oscillating_improper_integrals_diverge(self):
        # sin(x) on (-oo, oo) came back as AccumBounds(-2, 2), shown as an exact value.
        for function, lower in (("sin(x)", "-inf"), ("cos(x)", "0")):
            with self.subTest(function=function):
                self.assertEqual(
                    compute_general_integral(function, lower, "inf", timeout=0)["type"], "divergent"
                )
        self.assertEqual(
            compute_general_integral("exp(-x)*cos(x)", "0", "inf", timeout=0)["type"], "exact"
        )

    def test_correct_closed_forms_pass_the_numerical_check(self):
        for function, lower, upper, display in (
            ("abs(sin(x))", "0", "pi", "2"),
            ("1/sqrt(1-x^2)", "-1", "1", "π"),
            ("1/(2+cos(x))", "0", "2*pi", "2*sqrt(3)*π/3"),
            ("sin(x)^2", "0", "pi", "π/2"),
        ):
            with self.subTest(function=function):
                result = compute_tab1_result(function, lower, upper, timeout=0)
                self.assertEqual(result["raw_type"], "exact")
                self.assertEqual(result["display_str"], display)

    def test_exact_value_is_rejected_only_when_two_rules_contradict_it(self):
        wave = evaluate_symbolic_function("abs(sin(x))")
        value, error = contradicting_numeric_value(wave, 0.0, 10.0, 2.1609284709)
        self.assertAlmostEqual(value, 7 - math.cos(10 - 3 * math.pi), places=7)
        self.assertLess(error, 1e-6)
        self.assertIsNone(contradicting_numeric_value(wave, 0.0, math.pi, 2.0))
        # Polynomials are trusted, and a pole stops the numerical rules, so both stand.
        self.assertIsNone(
            contradicting_numeric_value(evaluate_symbolic_function("x^2"), 0.0, 1.0, 5.0)
        )
        self.assertIsNone(
            contradicting_numeric_value(evaluate_symbolic_function("tan(x)^2"), 0.0, 4.0, 5.0)
        )
        self.assertIsNone(contradicting_numeric_value(wave, 0.0, math.inf, 2.0))

    def test_divergent_definite_integral_is_not_shown_as_a_value(self):
        for lower, upper, raw in (("0", "1", "oo"), ("-1", "1", "nan")):
            with self.subTest(lower=lower):
                result = compute_tab1_result("1/x", lower, upper, timeout=0)
                self.assertEqual(result["raw_type"], "divergent")
                self.assertEqual(result["raw_result"], raw)
                self.assertIsNone(result["numeric_value"])

    def test_symbolic_answers_are_reused_across_timeouts_and_cancel_events(self):
        calls = []

        def run(target, args, timeout, cancel=None):
            calls.append(timeout)
            return target(*args)

        with patch.object(symbolic_methods, "_run_symbolic_with_timeout", run):
            first = compute_general_integral(
                "exp(-3*x)", "0", "inf", timeout=8, cancel=threading.Event()
            )
            again = compute_general_integral("exp(-3*x)", "0", "inf", timeout=4)
        self.assertEqual(calls, [8])
        self.assertEqual(first, again)
        self.assertIsNot(first, again)

    def test_numerical_integration_result(self):
        value, _error, segments = run_numerical_integration(
            prepare_tab2_inputs("x^2", "Simpson", "0", "1")
        )
        self.assertAlmostEqual(value, 1 / 3, places=10)
        self.assertEqual(segments[0]["diagnostics"]["method"], "Simpson")

    def test_numerical_methods_reject_infinite_limits(self):
        with self.assertRaisesRegex(ValueError, "choose Auto"):
            prepare_tab2_inputs("exp(-x)", "Simpson", "0", "inf")


if __name__ == "__main__":
    unittest.main()
