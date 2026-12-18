"""The Cauchy principal value of an integral that diverges at interior poles."""

import math
import time
import unittest
from unittest.mock import patch

import calculation
import integral_analysis
import principal_value as pv_module
from principal_value import principal_value, pv_poles


def slow_exact_pv(*_args):
    """Stands in for SymPy's principal_value() when it does not finish."""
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
            result = self.pv("tan(x)", "0", "3", timeout=3.0)
        self.assertLess(time.monotonic() - started, 5.0)
        self.assertIsNotNone(result)
        self.assertIsNone(result["raw"])
        self.assertEqual(result["source"], "numerical")


if __name__ == "__main__":
    unittest.main()
