"""Complex mode's Symbolic tab: exactly one chosen engine, its answer checked but never replaced."""

import unittest
from unittest.mock import patch

import calculation
import engine_choice
import fricas_engine
from giac_engine import giac_available
from symbolic_methods import SymbolicTimeoutError

from solving import Rational, simplify
from solving.parsing.solving_parser import parse_expr

NEEDS_FRICAS = unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
NEEDS_GIAC = unittest.skipUnless(giac_available(), "Giac is not installed")


def context(func, lower="", upper=""):
    return calculation.read_context(func, "", lower, upper)


def run(engine, func, lower="", upper=""):
    ctx = context(func, lower, upper)
    path = calculation.choose_path(calculation.AUTO_METHOD, ctx)
    return engine_choice.engine_result(engine, path, ctx, timeout=8)


class EngineListTests(unittest.TestCase):
    def test_engines_in_order_with_names(self):
        self.assertEqual(engine_choice.SYMBOLIC_ENGINES, ("sympy", "rubi", "fricas", "giac"))
        self.assertEqual(
            [engine_choice.ENGINE_NAMES[e] for e in engine_choice.SYMBOLIC_ENGINES],
            ["SymPy", "Rubi rules", "FriCAS", "Giac (KhiCAS)"],
        )

    def test_sympy_and_rubi_are_always_available(self):
        with (
            patch("giac_engine.giac_available", return_value=False),
            patch("fricas_session.fricas_command", return_value=None),
        ):
            self.assertEqual(
                [engine_choice.engine_available(e) for e in engine_choice.SYMBOLIC_ENGINES],
                [True, True, False, False],
            )

    def test_an_unavailable_engine_is_not_run(self):
        with patch("giac_engine.giac_available", return_value=False):
            result = run("giac", "x", "0", "1")
        self.assertEqual(result["engine_failure"], "unavailable")


class SymPyTests(unittest.TestCase):
    def test_definite_value_passes_its_check(self):
        result = run("sympy", "x*exp(x)", "0", "1")
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "1"))
        self.assertEqual((result["engine"], result["engine_check"]), ("sympy", "passed"))

    def test_improper_value(self):
        result = run("sympy", "exp(-x)", "0", "oo")
        self.assertEqual((result["type"], result["expr"]), ("exact", 1))
        self.assertEqual(result["engine_check"], "passed")

    def test_no_form_is_not_replaced_by_a_number(self):
        with patch("calculation.exact_attempt", return_value=_unevaluated_definite()):
            result = run("sympy", "x", "0", "1")
        self.assertEqual(result["engine_failure"], "no_form")
        self.assertIsNone(result["numeric_value"])

    def test_timeout(self):
        with patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError("slow")):
            result = run("sympy", "x", "0", "1")
        self.assertEqual(result["engine_failure"], "timeout")


class RubiTests(unittest.TestCase):
    def test_indefinite_keeps_the_derivation(self):
        result = run("rubi", "x*exp(x)")
        self.assertEqual(result["engine_check"], "passed")
        self.assertTrue(result["teaching_steps"])
        x = parse_expr("x")
        self.assertEqual(
            simplify(parse_expr(result["raw_result"]) - (x - 1) * parse_expr("exp(x)")), 0
        )
        record = calculation.build_record("exact", result, context("x*exp(x)"))
        self.assertEqual(record["engine"], "rubi")
        self.assertTrue(record["teaching_steps"])

    def test_definite_is_the_difference_of_the_antiderivative(self):
        result = run("rubi", "x*exp(x)", "0", "1")
        self.assertEqual(parse_expr(result["raw_result"]), 1)
        self.assertEqual(result["engine_check"], "passed")
        self.assertAlmostEqual(result["numeric_value"], 1.0)

    def test_integrand_outside_the_rules(self):
        result = run("rubi", "x^x")
        self.assertEqual(result["engine_failure"], "not_covered")


class CheckTests(unittest.TestCase):
    def test_a_wrong_value_is_rejected(self):
        with (
            patch.object(engine_choice, "_fricas_form", return_value="2"),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            result = run("fricas", "1/(1+x^2)", "0", "1")
        self.assertEqual((result["raw_result"], result["engine_check"]), ("", "failed"))
        self.assertIsNone(result["numeric_value"])

    def test_a_wrong_antiderivative_is_rejected(self):
        with (
            patch.object(engine_choice, "_fricas_form", return_value="x**3"),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            result = run("fricas", "x")
        self.assertEqual((result["raw_result"], result["engine_check"]), ("", "failed"))

    def test_without_a_number_the_value_is_unchecked(self):
        with patch("symbolic_methods.numerical_fallback", side_effect=ValueError("no")):
            result = run("sympy", "x*exp(x)", "0", "1")
        self.assertEqual(result["engine_check"], "unchecked")

    def test_engine_errors_count_as_no_form(self):
        with (
            patch.object(engine_choice, "_fricas_form", side_effect=RuntimeError("broken")),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            self.assertEqual(run("fricas", "x", "0", "1")["engine_failure"], "no_form")
        with (
            patch.object(engine_choice, "_fricas_form", side_effect=TimeoutError("slow")),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            self.assertEqual(run("fricas", "x", "0", "1")["engine_failure"], "timeout")


class JumpTests(unittest.TestCase):
    """Review finding 1: an antiderivative that jumps at a pole gives a wrong finite value."""

    def test_poles_are_divergent_before_endpoint_subtraction(self):
        for func, lo, hi in [("1/x^2", "-1", "1"), ("1/(x-2)", "3", "0"), ("1/x", "-1", "1")]:
            for engine in ("sympy", "rubi"):
                with self.subTest(engine=engine, func=func):
                    self.assertEqual(run(engine, func, lo, hi)["raw_type"], "divergent")
            self.assertEqual(
                calculation.auto_result("exact", context(func, lo, hi), timeout=8)["raw_type"],
                "divergent",
            )
        self.assertFalse(calculation.has_rational_pole(context("(x^2-1)/(x-1)", "0", "2")))

    def test_jump_does_not_become_an_answer(self):
        with patch.object(engine_choice, "_rubi_form", return_value="0"):
            result = run("rubi", "1/(2+cos(x))", "0", "2*pi")
        self.assertEqual(result["engine_failure"], "check_failed")
        self.assertIsNone(result["numeric_value"])

    def test_an_integrable_interior_singularity_still_passes(self):
        with (
            patch.object(engine_choice, "_fricas_form", return_value="6"),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            result = run("fricas", "x^(-2/3)", "-1", "1")
        self.assertIn(result["engine_check"], ("passed", "unchecked"))
        self.assertNotEqual(result["engine_check"], "failed")


class FriCASDivergenceTests(unittest.TestCase):
    """Complex mode's FriCAS engine says "Divergent", not "found no closed form"."""

    def test_fricas_divergence_is_a_divergent_result(self):
        with (
            patch.object(engine_choice, "_fricas_form", side_effect=fricas_engine.FriCASDiverges),
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
        ):
            result = run("fricas", "1/x^2", "0", "oo")
        self.assertNotIn("engine_failure", result)
        self.assertEqual((result["type"], result["engine"]), ("divergent", "fricas"))
        self.assertEqual(result["engine_check"], "unchecked")
        record = calculation.build_record("improper", result, context("1/x^2", "0", "oo"))
        self.assertEqual(record["display_value"], calculation.DIVERGENT)

    @NEEDS_FRICAS
    def test_real_fricas_on_the_screenshot_integral(self):
        self.assertEqual(run("fricas", "1/x^2", "0", "oo")["type"], "divergent")
        definite = run("fricas", "1/x^2", "0", "1")
        self.assertEqual((definite["kind"], definite["raw_type"]), ("definite", "divergent"))


class SpecialEndTests(unittest.TestCase):
    """Review finding 3: ends whose value SymPy cannot call real symbolically."""

    def test_rubi_definite_with_a_sine_integral(self):
        result = run("rubi", "sin(x)/x", "0", "1")
        self.assertEqual(result["engine_check"], "passed")
        self.assertAlmostEqual(result["numeric_value"], 0.946083070367183, places=10)

    def test_an_antiderivative_tending_to_infinity_means_divergence(self):
        # log(x) grows without bound, so the integral of 1/x on [1, oo) diverges.
        result = run("rubi", "1/x", "1", "oo")
        self.assertNotIn("engine_failure", result)
        self.assertEqual(result["type"], "divergent")
        record = calculation.build_record("improper", result, context("1/x", "1", "oo"))
        self.assertEqual(record["display_value"], calculation.DIVERGENT)
        self.assertEqual(record["engine"], "rubi")

    def test_rubi_definite_divergence(self):
        result = run("rubi", "1/x^2", "0", "1")
        self.assertEqual((result["kind"], result["raw_type"]), ("definite", "divergent"))
        record = calculation.build_record("exact", result, context("1/x^2", "0", "1"))
        self.assertEqual(record["display_value"], calculation.DIVERGENT)


class BudgetTests(unittest.TestCase):
    """Review finding 4: FriCAS keeps to one time limit across its requests."""

    def test_fricas_definite_shares_one_deadline(self):
        import time

        import fricas_engine as engine

        calls = []

        def slow_ask(lines, cancel, timeout):
            calls.append((time.monotonic(), timeout))
            time.sleep(0.3)
            return None

        with patch.object(engine, "_ask", side_effect=slow_ask):
            engine.fricas_definite("x", "0", "1", None, 1.0)
        self.assertGreater(len(calls), 1)
        first = calls[0][0]
        for when, timeout in calls:
            # Each request gets only what is left of the one limit, not a fresh
            # limit of its own. The slack allows for a slow CI runner.
            self.assertLessEqual(timeout, 1.0 - (when - first) + 0.05)

    def test_fricas_definite_stops_when_the_limit_is_spent(self):
        import time

        import fricas_engine as engine

        def slow_ask(lines, cancel, timeout):
            time.sleep(timeout + 0.01)
            return None

        with (
            patch.object(engine, "_ask", side_effect=slow_ask),
            self.assertRaises(TimeoutError),
        ):
            engine.fricas_definite("x", "0", "1", None, 0.2)


class DifferenceTests(unittest.TestCase):
    def test_finite_ends(self):
        self.assertEqual(engine_choice.antiderivative_difference("x**2/2", "0", "1"), "1/2")

    def test_reversed_limits(self):
        self.assertEqual(engine_choice.antiderivative_difference("x**2/2", "1", "0"), "-1/2")

    def test_infinite_end_uses_a_limit(self):
        self.assertEqual(engine_choice.antiderivative_difference("-exp(-x)", "0", "oo"), "1")

    def test_an_infinite_end_value_means_divergence(self):
        self.assertEqual(
            engine_choice.antiderivative_difference("log(x)", "0", "1"), engine_choice.DIVERGES
        )

    def test_infinity_minus_infinity_gives_none(self):
        self.assertIsNone(engine_choice.antiderivative_difference("x**2", "-oo", "oo"))

    def test_a_singular_finite_end_uses_a_one_sided_limit(self):
        # sqrt(x)*log(x) is undefined at 0 but tends to 0 from the right.
        self.assertEqual(
            parse_expr(engine_choice.antiderivative_difference("sqrt(x)*log(x)", "0", "1")), 0
        )


@NEEDS_FRICAS
class FriCASTests(unittest.TestCase):
    def test_antiderivative_only_fricas_writes_this_way(self):
        result = run("fricas", "sin(x^2)")
        self.assertIn("fresnels", result["raw_result"])
        self.assertEqual(result["engine_check"], "passed")

    def test_definite(self):
        result = run("fricas", "1/(1+x^2)", "0", "1")
        self.assertEqual((result["raw_result"], result["engine_check"]), ("pi/4", "passed"))
        self.assertNotIn("exact_source", result)


@NEEDS_GIAC
class GiacTests(unittest.TestCase):
    def test_definite(self):
        result = run("giac", "1/(1+x^2)", "0", "1")
        self.assertEqual(parse_expr(result["raw_result"]), parse_expr("pi/4"))
        self.assertEqual(result["engine_check"], "passed")

    def test_indefinite(self):
        result = run("giac", "2*x")
        self.assertEqual(parse_expr(result["raw_result"]), parse_expr("x**2"))
        self.assertEqual(result["engine_check"], "passed")


def _unevaluated_definite():
    return {
        "kind": "definite",
        "lower_text": "0",
        "upper_text": "1",
        "display_str": "≈ 0.5",
        "raw_result": "",
        "raw_type": "unevaluated",
        "numeric_value": Rational(1, 2),
        "numeric_err": 0.0,
    }


if __name__ == "__main__":
    unittest.main()
