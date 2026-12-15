import math
import threading
import unittest
from unittest.mock import patch

import calculation
import fricas_engine
from integration_engine import CalculationCancelled
from result_presenter import build_result_summary, build_symbolic_steps
from symbolic_methods import SymbolicTimeoutError


class FriCASFallbackTests(unittest.TestCase):
    def test_inputform_rejects_unknown_or_non_scalar_results(self):
        for text in ("[1,2]", "failed", "answerValue", "1.0E3", "rootOf(x^2+1)"):
            with self.subTest(text=text):
                self.assertIsNone(fricas_engine._read_answer(f'(5)  "{text}"\n Type: String'))
        self.assertEqual(
            str(fricas_engine._read_answer('(5) "pi()/4"\n Type: String')),
            "pi/4",
        )

    def test_returns_to_numerical_result_when_answer_disagrees(self):
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError),
            patch("giac_engine.giac_integrate", return_value=None),
            patch("fricas_engine.fricas_integrate", return_value="7"),
            patch("value_recognition.recognize_value", return_value=None),
        ):
            result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "unevaluated")
        self.assertAlmostEqual(result["numeric_value"], math.pi / 4)

    def test_cancel_before_launch(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(CalculationCancelled):
            fricas_engine.fricas_integrate({}, cancel)

    @unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
    def test_real_fricas_through_auto_and_the_result_workspace(self):
        for text, lower, upper, path, expected in [
            ("1/(1+x^2)", "1", "0", "exact", "-pi/4"),
            ("exp(-x)", "0", "inf", "improper", "1"),
            ("x*exp(x)", "", "", "exact", "(x - 1)*exp(x)"),
        ]:
            with (
                self.subTest(text=text),
                patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError),
                patch("giac_engine.giac_integrate", return_value=None),
            ):
                context = calculation.read_context(text, "", lower, upper)
                result = calculation.auto_result(path, context, timeout=None)
                record = calculation.build_record(path, result, context)
                self.assertEqual((record["exact_source"], record["raw"]), ("fricas", expected))
                self.assertEqual(build_result_summary(record)["exact"]["note_key"], "fricas_note")
                rules = {
                    "1/(1+x^2)": "step_bounds",
                    "exp(-x)": "step_evaluate_limits",
                    "x*exp(x)": "step_parts_formula",
                }
                self.assertIn(rules[text], [step["key"] for step in build_symbolic_steps(record)])

    @unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
    def test_rejects_pole_as_exact_value(self):
        context = calculation.read_context("1/x", "", "-1", "1")
        self.assertIsNone(fricas_engine.fricas_integrate(context))
