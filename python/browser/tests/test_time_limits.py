"""SymPy has no time limit of its own in the browser; ``time_limits`` gives it one."""

import math
import sys
import time
import unittest
from unittest.mock import patch

import calculation
import integral_dispatcher
import teaching_steps
import time_limits
from parser_utils import evaluate_symbolic_function, x_sym


def auto(function, lower="", upper=""):
    context = calculation.read_context(function, "", lower, upper)
    path = calculation.choose_path("Auto", context)
    return calculation.auto_result(path, context, timeout=None)


class TimeLimitTests(unittest.TestCase):
    def test_the_rules_answer_when_the_derivation_goes_on_and_on(self):
        for function, expected in (
            ("tan(x)*log(abs(sec(x)))", "log(Abs(sec(x)))**2/2"),
            ("(1-2*x)/((1+x)^2*x^(2/3))", "3*x**(1/3)/(x + 1)"),
            (
                "log(log(x))*log(log(log(x)))/(x*log(x))",
                "log(log(x))**2*log(log(log(x)))/2 - log(log(x))**2/4",
            ),
        ):
            with self.subTest(function=function):
                started = time.monotonic()
                self.assertEqual(auto(function)["raw_result"], expected)
                limit = integral_dispatcher.STEP_SECONDS + 4
                self.assertLess(time.monotonic() - started, limit)

    def test_a_stopped_derivation_leaves_nothing_behind(self):
        from solving.integrals import manualintegrate

        expr = evaluate_symbolic_function("x*exp(x)*sin(x)")
        with time_limits.time_limit(0) as limit:
            teaching_steps.derive_antiderivative(expr, x_sym)
        self.assertTrue(limit.reached)
        self.assertFalse(manualintegrate._integral_cache)
        self.assertIsNone(sys.monitoring.get_tool(sys.monitoring.OPTIMIZER_ID))
        self.assertIsNotNone(teaching_steps.derive_antiderivative(expr, x_sym))

    def test_the_limit_stops_work_that_never_looks_at_a_clock(self):
        # Each keeps SymPy busy in another place: heurisch, polynomials, limits.
        for function, lower, upper in (
            ("sin(23*x)/sin(x)", "0", "pi/2"),
            ("tan(x)^(1/3)/(sin(x)+cos(x))^2", "0", "pi/2"),
            ("log(1+x)/(1+x^2)", "0", "1"),
        ):
            with self.subTest(function=function):
                context = calculation.read_context(function, "", lower, upper)
                started = time.monotonic()
                with time_limits.time_limit(1) as limit:
                    calculation.exact_attempt(context, timeout=None)
                self.assertTrue(limit.reached)
                self.assertLess(time.monotonic() - started, 3)

    def test_a_limit_inside_a_limit_does_nothing(self):
        with time_limits.time_limit(60) as outer:
            with time_limits.time_limit(0) as inner:
                self.assertIsNotNone(
                    teaching_steps.derive_antiderivative(evaluate_symbolic_function("x^2"), x_sym)
                )
            self.assertIsNotNone(sys.monitoring.get_tool(sys.monitoring.OPTIMIZER_ID))
        self.assertFalse(outer.reached or inner.reached)

    def test_an_error_inside_passes_through(self):
        with self.assertRaises(ValueError), time_limits.time_limit(60):
            raise ValueError
        self.assertIsNone(sys.monitoring.get_tool(sys.monitoring.OPTIMIZER_ID))

    def test_a_named_function_is_found_on_a_slow_phone(self):
        with patch.object(integral_dispatcher, "SYMPY_SECONDS", 0.02):
            result = auto("sin(x)/x", "0", "pi")
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "Si(pi)"))

    def test_nested_roots_have_the_time_of_a_slow_phone(self):
        with patch.object(integral_dispatcher, "SYMPY_SECONDS", 0.05):
            result = auto("(x^(1/3)-1)^(1/3)", "-8", "8")
        self.assertEqual(result["raw_type"], "exact")
        self.assertAlmostEqual(result["numeric_value"], -5.68264481665, 9)

    def test_the_number_comes_when_sympy_runs_out_of_time(self):
        started = time.monotonic()
        with patch.object(integral_dispatcher, "SYMPY_SECONDS", 1.0):
            result = auto("log(1+x)/(1+x^2)", "0", "1")
        self.assertAlmostEqual(result["numeric_value"], math.pi * math.log(2) / 8, places=12)
        self.assertLess(time.monotonic() - started, 12)

    def test_ordinary_integrals_keep_their_steps(self):
        for function in ("x*exp(x)", "exp(2*x)*cos(3*x)", "x^3/(x^2-4)"):
            with self.subTest(function=function):
                self.assertTrue(auto(function)["teaching_steps"])


if __name__ == "__main__":
    unittest.main()
