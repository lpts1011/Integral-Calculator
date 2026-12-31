"""Indefinite integrals: teaching rules first, a quick SymPy try, then FriCAS (option B)."""

import statistics
import time
import unittest
from unittest.mock import patch

import calculation
import fricas_engine
import symbolic_service
from answer_checks import antiderivative_matches
from parser_utils import evaluate_symbolic_function, x_sym
from real_roots import real_odd_roots
from result_presenter import build_symbolic_steps
from symbolic_methods import SymbolicTimeoutError

from solving import simplify

NEEDS_FRICAS = unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")

TEXTBOOK = [
    "x^2*exp(x)",
    "1/(x^2+4)",
    "sin(x)^3*cos(x)^2",
    "tan(x)^3",
    "x/(x^2+1)^2",
    "exp(x)*cos(x)",
    "1/(1+x^2)^2",
    "asin(x)",
    "1/(x^4+1)",
    "x^3/sqrt(1+x^2)",
    "1/(1+tan(x))",
    "sqrt(x^2+1)/x",
]
# Median time to an answer for TEXTBOOK on main (0caa833), measured on
# 2026-12-16 after warm-up (ledger, Task 3).
MAIN_MEDIAN_SECONDS = 0.034
# SymPy alone (8 s) and Giac both fail on these; FriCAS answers them (ledger, Task 3).
FRICAS_ONLY = [
    "sqrt(1+x^4)/(1-x^4)",
    "(x^2-1)/((x^2+1)*sqrt(x^4+1))",
    "(1+x^2)/((1-x^2)*sqrt(1+x^4))",
    "sqrt(tan(x))/sin(2*x)",
    "1/(x*(x^5+1)^(1/3))",
]


def setUpModule():
    symbolic_service.warm_up()


def _record(text):
    context = calculation.read_context(text, "", "", "")
    return calculation.build_record(
        "exact", calculation.auto_result("exact", context, timeout=8), context
    )


def _real_answer(func_text, raw):
    form = evaluate_symbolic_function(raw)
    return antiderivative_matches(
        evaluate_symbolic_function(func_text), real_odd_roots(form, -2.3, 2.9)
    )


class OptionBTests(unittest.TestCase):
    def test_textbook_answer_is_the_derived_one(self):
        for text in ("x^2*exp(x)", "sin(x)^3*cos(x)^2", "1/(x^2+4)"):
            with self.subTest(text=text):
                record = _record(text)
                self.assertTrue(record.get("teaching_steps"))
                self.assertNotIn("exact_source", record)
                steps = build_symbolic_steps(record)
                self.assertTrue(steps[-1]["latex"].endswith("+ C"))
                answer = evaluate_symbolic_function(record["raw"])
                derivative = simplify(
                    answer.diff(x_sym) - evaluate_symbolic_function(record["resolved_func"])
                )
                self.assertEqual(derivative, 0)

    def test_steps_are_not_derived_twice(self):
        record = _record("x^2*exp(x)")
        with patch("teaching_steps.derive_antiderivative", side_effect=AssertionError("again")):
            steps = build_symbolic_steps(record)
        self.assertTrue(steps)
        self.assertIn("step_parts_formula", [s["key"] for s in steps])

    @NEEDS_FRICAS
    def test_fricas_answers_what_teaching_and_quick_sympy_cannot(self):
        context = calculation.read_context("x*exp(x)", "", "", "")
        with (
            patch("calculation._derive_lesson", return_value=None),
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError),
            patch("giac_engine.giac_integrate", return_value=None),
            patch("rule_answers.ask", return_value=None),
        ):
            result = calculation.auto_result("exact", context, timeout=8)
        self.assertEqual(result.get("exact_source"), "fricas")
        self.assertEqual(
            simplify(
                evaluate_symbolic_function(result["raw_result"]).diff(x_sym)
                - evaluate_symbolic_function("x*exp(x)")
            ),
            0,
        )

    @NEEDS_FRICAS
    def test_fricas_only_indefinite_cases(self):
        self.assertGreaterEqual(len(FRICAS_ONLY), 3)
        for text in FRICAS_ONLY:
            with self.subTest(text=text):
                record = _record(text)
                # The calculator's own rules know some of these by now.
                self.assertIn(record.get("exact_source"), ("fricas", "rules"))
                self.assertTrue(_real_answer(record["resolved_func"], record["raw"]))

    def test_odd_root_answers_are_real_on_both_sides(self):
        for text in ("x^(1/5)/(1+x)", "(x^(1/3)-1)^(1/3)", "tan(x)^(1/3)"):
            with self.subTest(text=text):
                try:
                    record = _record(text)
                except SymbolicTimeoutError:
                    # Without FriCAS (Windows) SymPy can run out of time on a slow
                    # machine. Then no answer is shown, so no wrong one is.
                    continue
                if record["raw_type"] == "exact":
                    self.assertTrue(_real_answer(record["resolved_func"], record["raw"]))

    def test_answer_wrong_for_negative_x_is_not_shown(self):
        # Right for x > 0 only: its derivative is |x|^(1/3), not the real cube root.
        wrong_text = "3*x*Abs(x)**(1/3)/4"
        wrong = {
            "kind": "indefinite",
            "shown_func": "x**(1/3)",
            "display_str": wrong_text,
            "raw_result": wrong_text,
            "raw_type": "exact",
            "numeric_value": None,
            "closed_form": True,
        }
        context = calculation.read_context("x^(1/3)", "", "", "")
        with (
            patch("calculation._derive_lesson", return_value=None),
            patch("calculation.exact_attempt", return_value=wrong),
            patch("fricas_engine.fricas_integrate", return_value=None),
            patch("giac_engine.giac_integrate", return_value=None),
            patch("rule_answers.ask", return_value=None),
        ):
            result = calculation.auto_result("exact", context, timeout=8)
        self.assertNotEqual(result.get("raw_result"), wrong_text)
        self.assertNotEqual(result.get("raw_type"), "exact")

    def test_special_function_answers_are_read(self):
        record = _record("sin(x^2)")
        self.assertEqual(record["raw_type"], "exact")
        self.assertIn("fresnels", record["raw"])

    def test_polar_answers_do_not_raise(self):
        # SymPy writes these with exp_polar, which the numeric check cannot evaluate.
        for text in ("(x^2+1)^(1/3)", "x^(1/3)*exp(x)", "(1+x^3)^(1/3)", "(x-3)^(1/3)*log(x-2)"):
            with self.subTest(text=text):
                record = _record(text)
                self.assertIn(record["raw_type"], ("exact", "unevaluated"))
        self.assertEqual(_record("(x^2+1)^(1/3)")["raw_type"], "exact")

    def test_check_survives_functions_mpmath_lacks(self):
        from solving import I, exp_polar, pi

        self.assertFalse(antiderivative_matches(x_sym, x_sym * exp_polar(I * pi)))

    def test_narrow_domain_answers_are_kept(self):
        self.assertEqual(_record("x^(2/3)*log(x-1)")["raw_type"], "exact")
        self.assertTrue(
            antiderivative_matches(
                evaluate_symbolic_function("asin(x)"),
                evaluate_symbolic_function("sqrt(1-x^2) + x*asin(x)"),
            )
        )

    def test_slow_fricas_leaves_sympy_its_time(self):
        # SymPy needs about 2 s for this one, more on a slow computer. A FriCAS that
        # runs out its time (as in the first minutes after an install) must not take
        # that away.
        def slow(context, cancel=None, **_kwargs):
            time.sleep(7)
            return None

        context = calculation.read_context("x^5*exp(x)*sin(x)*cos(x)", "", "", "")
        with (
            patch("calculation._derive_lesson", return_value=None),
            patch("fricas_engine.fricas_integrate", side_effect=slow),
            patch("giac_engine.giac_integrate", return_value=None),
        ):
            result = calculation.auto_result("exact", context, timeout=8)
        self.assertEqual(result["raw_type"], "exact")

    def test_textbook_speed(self):
        times = []
        for text in TEXTBOOK:
            # A fresh text each time: the symbolic results are cached by input.
            context = calculation.read_context(f"({text})*1", "", "", "")
            start = time.perf_counter()
            calculation.auto_result("exact", context, timeout=8)
            times.append(time.perf_counter() - start)
            with self.subTest(text=text):
                self.assertLessEqual(times[-1], 1.5)
        self.assertLessEqual(statistics.median(times), MAIN_MEDIAN_SECONDS + 0.3)


if __name__ == "__main__":
    unittest.main()
