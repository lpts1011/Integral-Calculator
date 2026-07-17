"""floor, ceil, mod, max and min, honest error estimates, and real forms for real values."""

import math
import time
import unittest

import calculation
from complex_mode_info import step_preview
from parser_utils import evaluate_symbolic_function
from step_functions import jump_points
from verification import verify

from math_editor.syntax import FieldRole, normalize_mathlive_text


def auto(function, lower="", upper=""):
    context = calculation.read_context(function, "", lower, upper)
    path = calculation.choose_path("Auto", context)
    result = calculation.auto_result(path, context, timeout=None)
    return calculation.build_record(path, result, context)


def numerical(method, function, lower, upper):
    context = calculation.read_context(function, "", lower, upper)
    _inputs, (value, error, segments) = calculation.run_numerical(method, context)
    return value, error, segments


class StepFunctionTests(unittest.TestCase):
    def test_exact_values_between_the_jumps(self):
        for text, lower, upper, expected in (
            ("floor(x)", "0", "7/2", "9/2"),
            ("ceil(x)", "0", "2", "3"),
            ("mod(x,2)", "0", "5", "9/2"),
            ("mod(x,2)", "-3", "3", "6"),
            ("x*floor(x)", "-1", "2", "2"),
            ("x*floor(x)", "2", "-1", "-2"),
            ("floor(x^2)", "0", "2", "-sqrt(3) - sqrt(2) + 5"),
            ("floor(10*x)", "0", "1", "9/2"),
            ("floor(2*sin(x))", "0", "pi", "2*pi/3"),
            ("max(x,1)", "0", "3", "5"),
            ("min(x,1)", "0", "3", "5/2"),
        ):
            with self.subTest(text=text, lower=lower):
                record = auto(text, lower, upper)
                self.assertEqual((record["raw_type"], str(record["raw"])), ("exact", expected))

    def test_an_infinite_interval_gives_a_number(self):
        self.assertAlmostEqual(
            auto("exp(-floor(x))", "0", "inf")["numeric_value"], math.e / (math.e - 1), places=7
        )

    def test_an_antiderivative_that_jumps_is_not_given(self):
        for text in ("floor(x)", "mod(x,2)"):
            with self.subTest(text=text):
                self.assertEqual(auto(text)["display_value"], calculation.NO_CLOSED_FORM)
        context = calculation.read_context("floor(x)", "", "", "")
        candidate = {"kind": "indefinite", "raw_result": "x*floor(x)"}
        self.assertEqual(verify("exact", context, candidate), "failed")

    def test_jumps_are_listed_once_and_not_without_end(self):
        def jumps(text, lower, upper):
            return [float(p) for p in jump_points(evaluate_symbolic_function(text), lower, upper)]

        self.assertEqual(jumps("floor(x)+ceil(x)", 0, 3), [1.0, 2.0])
        self.assertEqual(jumps("floor(x)", 0, 1e6), [])
        self.assertEqual(jumps("sign(x-1/4)", 0, 1), [0.25])

    def test_every_rule_uses_its_own_side_of_a_jump(self):
        for method in ("Simpson", "Trapezoidal", "Romberg", "Simpson 3/8", "Monte Carlo"):
            with self.subTest(method=method):
                value, _error, segments = numerical(method, "floor(10*x)", "0", "1")
                self.assertEqual(len(segments), 10)
                self.assertAlmostEqual(value, 4.5, places=10)
        self.assertIn("in 3 pieces", step_preview("Simpson", "0", "3", "", "floor(x)"))
        long = step_preview("Simpson", "0", "40", "", "floor(x)")
        self.assertIn("n = 80000 subintervals in 40 pieces", long)
        self.assertNotIn("+", long)

    def test_many_pieces_share_the_evaluation_budget(self):
        for method in ("Simpson", "Simpson 3/8", "Trapezoidal", "Rectangle", "Monte Carlo"):
            with self.subTest(method=method):
                value, _error, segments = numerical(method, "floor(x)", "0", "900")
                self.assertEqual(len(segments), 900)
                self.assertAlmostEqual(value, 899 * 450, places=4)
                panels = segments[0]["diagnostics"]["parameters"]
                count = panels.get("intervals") or panels["samples"]
                preview = step_preview(method, "0", "900", "", "floor(x)")
                self.assertIn(str(count * 900), preview)
                self.assertNotIn("Too many", preview)

    def test_the_editor_reads_the_names(self):
        for typed in ("floor(x)", "f l o o r (x)", "m o d (x,2)", "m a x (x,1)", "c e i l (x)"):
            with self.subTest(typed=typed):
                state = normalize_mathlive_text(typed, FieldRole.EXPRESSION)
                self.assertEqual(state.calculator_text, typed.replace(" ", ""))

    def test_the_editor_reads_logarithms_with_a_base(self):
        for shown, read in (
            ("log 10(x)", "log10(x)"),
            ("log _(2)(x)", "log(x,2)"),
            ("log _2(x)", "log(x,2)"),
            ("log _(2)(log _(3)(x))/x", "log(log(x,3),2)/x"),
            ("log (x)^2", "log(x)^2"),
        ):
            with self.subTest(shown=shown):
                state = normalize_mathlive_text(shown, FieldRole.EXPRESSION)
                self.assertEqual((state.status, state.calculator_text), ("valid", read))


class HonestErrorTests(unittest.TestCase):
    def test_a_value_sampled_on_a_repeating_pattern_is_not_converged(self):
        value, error, segments = numerical("Simpson 3/8", "sin(100*x)^2", "0", "pi")
        self.assertGreater(abs(value - math.pi / 2), 0.1)
        self.assertGreater(error, 1e-3)
        self.assertEqual(segments[0]["diagnostics"]["status"], "tolerance_not_met")

    def test_a_narrow_peak_is_not_reported_as_zero(self):
        peak, true = "exp(-10000*(x-0.3)^2)", math.sqrt(math.pi) / 100
        value, _error, _segments = numerical("Romberg", peak, "-100", "100")
        self.assertAlmostEqual(value, true, places=8)
        for method in ("Simpson 3/8", "Simpson", "Trapezoidal", "Rectangle"):
            with self.subTest(method=method):
                value, error, segments = numerical(method, peak, "-100", "100")
                self.assertGreater(error, abs(value - true) / 20)
                self.assertEqual(segments[0]["diagnostics"]["status"], "tolerance_not_met")

    def test_monte_carlo_is_exact_beside_a_jump(self):
        value, _error, segments = numerical("Monte Carlo", "sign(x-0.3)", "-1", "1")
        self.assertEqual(len(segments), 2)
        self.assertAlmostEqual(value, -0.6, places=10)


class RealFormTests(unittest.TestCase):
    def test_a_real_value_is_not_written_with_i(self):
        context = calculation.read_context("log(x)^2/(1+x^2)", "", "0", "inf")
        out = calculation.exact_attempt(context, timeout=None)
        self.assertTrue(calculation.written_with_i("improper", out))
        record = auto("log(x)^2/(1+x^2)", "0", "inf")
        self.assertNotIn("I", str(record.get("recognized") or record["raw"]).replace("Pi", ""))
        self.assertAlmostEqual(record["numeric_value"], math.pi**3 / 8, places=8)

    def test_known_constants_are_recognized_within_the_time_allowed(self):
        from value_recognition import _identify

        for text, lower, upper, value, expected in (
            ("log(sin(x))", "0", "pi", -math.pi * math.log(2), "-pi*log(2)"),
            ("log(x)^2/(1+x^2)", "0", "inf", math.pi**3 / 8, "pi**3/8"),
            ("x^3/(exp(x)-1)", "0", "inf", math.pi**4 / 15, "pi**4/15"),
        ):
            with self.subTest(text=text):
                started = time.monotonic()
                self.assertEqual(_identify(text, lower, upper, value), expected)
                self.assertLess(time.monotonic() - started, 1.0)


if __name__ == "__main__":
    unittest.main()
