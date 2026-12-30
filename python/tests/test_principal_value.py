"""The Cauchy principal value of an integral that diverges at interior poles."""

import math
import time
import unittest
from unittest.mock import patch

import calculation
import integral_analysis
import principal_value as pv_module
from parser_utils import parse_input_to_solving
from principal_value import principal_value, pv_poles
from symbolic_service import BESIDE, MAIN


def slow_exact_pv(*_args):
    """Stands in for SymPy's principal_value() when it does not finish."""
    if MAIN is BESIDE:
        raise TimeoutError  # In the browser nothing could end the wait.
    time.sleep(10)
    return None


def report(func, lower, upper):
    context = calculation.read_context(func, "", lower, upper)
    return context, integral_analysis.analyze_bounds(context["resolved_func"], lower, upper)


class PrincipalValueTests(unittest.TestCase):
    def pv(self, func, lower, upper, **kwargs):
        return principal_value(*report(func, lower, upper), **kwargs)

    def test_odd_pole_gives_zero(self):
        result = self.pv("1/x", "-1", "1")
        self.assertEqual(result["raw"], "0")
        self.assertEqual(result["value"], 0.0)
        self.assertEqual(result["source"], "exact")

    def test_asymmetric_interval(self):
        result = self.pv("1/x", "-1", "2")
        self.assertEqual(result["raw"], "log(2)")
        self.assertAlmostEqual(result["value"], math.log(2), places=12)

    def test_small_values_are_not_rounded_to_zero(self):
        self.assertEqual(self.pv("tan(x)", "0", "pi")["raw"], "0")
        tiny = self.pv("1/x+10^(-32)", "-1", "1")
        self.assertTrue(math.isclose(tiny["value"], 2e-32, rel_tol=1e-7))

    def test_zero_without_symmetry(self):
        for function in ("1/x+x^2-1/3", "1/x+cos(pi*x)"):
            with self.subTest(function=function):
                self.assertEqual(self.pv(function, "-1", "1")["raw"], "0")

    def test_shifted_pole(self):
        self.assertEqual(self.pv("1/(x-1)", "0", "3")["raw"], "log(2)")

    def test_two_poles(self):
        self.assertEqual(self.pv("1/(x^2-1)", "-2", "2")["raw"], "-log(3)")

    def test_unrecognised_value_is_numerical(self):
        result = self.pv("tan(x)", "0", "3", timeout=6.0)
        self.assertIsNone(result["raw"])
        self.assertEqual(result["source"], "numerical")
        self.assertAlmostEqual(result["value"], -math.log(abs(math.cos(3))), places=9)

    def test_even_pole_has_no_principal_value(self):
        self.assertIsNone(self.pv("1/x^2", "-1", "1"))

    def test_pole_at_an_endpoint_has_none(self):
        self.assertIsNone(self.pv("1/x", "0", "1"))

    def test_convergent_integral_has_none(self):
        self.assertIsNone(pv_poles(report("x", "0", "1")[1]))

    def test_infinite_limit_has_none(self):
        self.assertIsNone(pv_poles(report("1/x", "-1", "oo")[1]))

    def test_slow_exact_form_falls_back_to_number(self):
        self.pv("1/x", "-1", "1")  # start the worker outside the measured time
        started = time.monotonic()
        with patch.object(pv_module, "exact_pv", slow_exact_pv):
            result = self.pv("1/(x^2-3)", "0", "3", timeout=3.0)
        self.assertLess(time.monotonic() - started, 5.0)
        self.assertIsNotNone(result)
        self.assertIsNone(result["raw"])
        self.assertEqual(result["source"], "numerical")

    def test_unrecognised_value_is_fast(self):
        self.pv("1/x", "-1", "1")  # start the worker outside the measured time
        started = time.monotonic()
        result = self.pv("tan(x)", "0", "3")
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(result["source"], "numerical")

    def test_logs_of_small_primes_are_recognised_quickly(self):
        self.pv("1/x", "-1", "1")
        started = time.monotonic()
        result = self.pv("x/(x^2-2)", "0", "3")
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(result["source"], "exact")
        value = float(parse_input_to_solving(result["raw"]))
        self.assertAlmostEqual(value, (math.log(7) - math.log(2)) / 2, places=12)

    def test_rational_integrand_gets_sympy_form(self):
        result = self.pv("1/(x^2-3)", "0", "3")
        self.assertEqual(result["source"], "exact")
        self.assertIn("sqrt(3)", result["raw"])
        self.assertNotIn("I", result["raw"].replace("Integral", ""))
        self.assertAlmostEqual(float(parse_input_to_solving(result["raw"])), -0.380172998150473)


if __name__ == "__main__":
    unittest.main()
