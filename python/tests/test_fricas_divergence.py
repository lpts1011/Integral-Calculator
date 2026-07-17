"""The FriCAS verification row for divergent integrals (HANDOFF M6).

∫₀^∞ 1/x² dx is divergent; the row used to say "FriCAS found no closed form",
which reads as disagreement. FriCAS reports infinite values; use them.
"""

import unittest
from pathlib import Path
from unittest.mock import patch

import fricas_check
import fricas_engine

from locales import en
from solving import oo
from solving.parsing.solving_parser import parse_expr

PROJECT = Path(__file__).resolve().parents[1]
NEEDS_FRICAS = unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
DIVERGENT = {"type": "improper", "raw": "", "raw_type": "divergent", "numeric_value": None}
FINITE = {"type": "definite", "raw": "1", "raw_type": "exact", "numeric_value": 1.0}
NO_VALUE = {"type": "definite", "raw": "", "raw_type": "unevaluated", "numeric_value": None}
STATES = ("agrees_diverges", "says_diverges", "diverges", "no_finite")


class CompareTests(unittest.TestCase):
    def test_fricas_agrees_that_it_diverges(self):
        self.assertEqual(
            fricas_check.compare({"state": "diverges"}, DIVERGENT), {"state": "agrees_diverges"}
        )

    def test_fricas_diverges_but_a_value_is_shown(self):
        self.assertEqual(
            fricas_check.compare({"state": "diverges"}, FINITE), {"state": "says_diverges"}
        )

    def test_fricas_diverges_and_nothing_is_shown(self):
        self.assertEqual(
            fricas_check.compare({"state": "diverges"}, NO_VALUE), {"state": "diverges"}
        )

    def test_no_form_beside_a_divergent_result(self):
        self.assertEqual(
            fricas_check.compare({"state": "no_form"}, DIVERGENT), {"state": "no_finite"}
        )

    def test_no_form_beside_a_value_is_unchanged(self):
        self.assertEqual(fricas_check.compare({"state": "no_form"}, FINITE), {"state": "no_form"})


class EngineTests(unittest.TestCase):
    def test_infinite_answers_are_read_as_infinity(self):
        class Session:
            def __init__(self, text):
                self.text = text

            def evaluate(self, lines, timeout, cancel):
                return self.text

        for text, value in (("plusInfinity()", oo), ("minusInfinity()", -oo)):
            with (
                self.subTest(text=text),
                patch.object(fricas_engine, "default_session", return_value=Session(text)),
            ):
                self.assertEqual(fricas_engine._ask(["x"], None), value)

    def test_an_infinite_definite_answer_means_divergence(self):
        with (
            patch.object(fricas_engine, "_ask", return_value=oo),
            self.assertRaises(fricas_engine.FriCASDiverges),
        ):
            fricas_engine.fricas_definite("1/x", "1", "oo")

    def test_an_infinite_end_of_the_antiderivative_means_divergence(self):
        primitive = parse_expr("-1/x")
        # Own definite integral: nothing; primitive; limit at oo; limit at 0+.
        answers = [None, primitive, parse_expr("0"), -oo]
        with (
            patch.object(fricas_engine, "_ask", side_effect=answers),
            self.assertRaises(fricas_engine.FriCASDiverges),
        ):
            fricas_engine.fricas_definite("1/x^2", "0", "oo")

    def test_infinity_minus_infinity_is_not_called_divergent(self):
        primitive = parse_expr("log(x)")
        answers = [None, primitive, oo, oo]
        with patch.object(fricas_engine, "_ask", side_effect=answers):
            self.assertIsNone(fricas_engine.fricas_definite("1/x", "0", "oo"))

    def test_definite_answer_reports_divergence(self):
        with (
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
            patch.object(
                fricas_engine, "fricas_definite", side_effect=fricas_engine.FriCASDiverges
            ),
        ):
            answer = fricas_check.definite_answer(
                {"resolved_func": "1/x^2", "lower": "0", "upper": "oo"}
            )
        self.assertEqual(answer, {"state": "diverges"})


@NEEDS_FRICAS
class RealFriCASTests(unittest.TestCase):
    def test_the_screenshot_integral(self):
        context = {"resolved_func": "x**(-2)", "lower": "0", "upper": "oo"}
        self.assertEqual(fricas_check.definite_answer(context), {"state": "diverges"})

    def test_fricas_own_infinite_answer(self):
        context = {"resolved_func": "1/x", "lower": "1", "upper": "oo"}
        self.assertEqual(fricas_check.definite_answer(context), {"state": "diverges"})

    def test_a_convergent_integral_is_unaffected(self):
        context = {"resolved_func": "x**(-2)", "lower": "1", "upper": "oo"}
        self.assertEqual(fricas_check.definite_answer(context)["form"], "1")


class TextTests(unittest.TestCase):
    def test_each_state_has_text_and_reaches_the_page(self):
        workspace = (PROJECT / "qt_result_workspace.py").read_text(encoding="utf-8")
        page = (PROJECT / "math_editor" / "resources" / "results.html").read_text(encoding="utf-8")
        for state in STATES:
            with self.subTest(state=state):
                self.assertIn(f"fricas_{state}", en.UI)
                self.assertIn(f'"fricas_{state}"', workspace)
                self.assertIn(f"{state}: 'fricas_{state}'", page)
        self.assertEqual(en.UI["fricas_agrees_diverges"], "✓ FriCAS agrees: the integral diverges")
        self.assertIn("['differs', 'says_diverges'].includes(check.state)", page)


if __name__ == "__main__":
    unittest.main()
