"""FriCAS's definite value, compared with the result already shown."""

import math
import unittest
from unittest.mock import patch

import calculation
import fricas_check
import fricas_engine
from symbolic_methods import SymbolicTimeoutError

NEEDS_FRICAS = unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")


def _record(raw, raw_type="exact", value=math.pi / 4, kind="definite", func="1/(1+x**2)"):
    return {
        "type": kind,
        "resolved_func": func,
        "lower": "0",
        "upper": "1",
        "raw": raw,
        "raw_type": raw_type,
        "numeric_value": value,
    }


class CompareTests(unittest.TestCase):
    def test_agrees(self):
        self.assertEqual(
            fricas_check.compare({"form": "pi/4"}, _record("pi/4")),
            {"state": "agrees", "latex": None},
        )
        check = fricas_check.compare({"form": "atan(1/2) + atan(1/3)"}, _record("pi/4"))
        self.assertEqual(check["state"], "agrees")
        self.assertTrue(check["latex"])

    def test_found_when_main_has_only_a_number(self):
        check = fricas_check.compare({"form": "pi/4"}, _record("", raw_type="unevaluated"))
        self.assertEqual(check["state"], "found")
        self.assertIn("pi", check["latex"])

    def test_recognized_value_counts_as_the_shown_exact_value(self):
        check = fricas_check.compare({"form": "pi/4"}, _record("pi/4", raw_type="recognized"))
        self.assertEqual(check["state"], "agrees")

    def test_differs_warns(self):
        check = fricas_check.compare({"form": "pi/4 + 1/10**15"}, _record("pi/4"))
        self.assertEqual(check["state"], "differs")
        self.assertTrue(check["latex"])
        self.assertTrue(check["fricas_value"].startswith("0.785398"))
        self.assertTrue(check["shown_value"].startswith("0.785398"))

    def test_wrong_fricas_value_is_no_form(self):
        self.assertEqual(fricas_check.compare({"form": "7"}, _record("pi/4")), {"state": "no_form"})

    def test_jump_inside_the_interval_is_rejected(self):
        record = _record("2*sqrt(3)*pi/3", value=2 * math.pi / math.sqrt(3), func="1/(2+cos(x))")
        self.assertEqual(fricas_check.compare({"form": "0"}, record), {"state": "no_form"})

    def test_improper_exact_without_a_number_uses_its_own_value(self):
        record = _record("1", value=None, kind="improper", func="exp(-x)")
        self.assertEqual(fricas_check.compare({"form": "1"}, record)["state"], "agrees")
        self.assertEqual(fricas_check.compare({"form": "2"}, record), {"state": "no_form"})

    def test_states_pass_through(self):
        for state in ("no_form", "timeout"):
            with self.subTest(state=state):
                self.assertEqual(
                    fricas_check.compare({"state": state}, _record("pi/4")), {"state": state}
                )

    def test_wrong_shown_value_is_flagged_end_to_end(self):
        # The shown exact value pi/3 is wrong; its record carries pi/3 evaluated as
        # its number, so FriCAS must be judged against an independent quadrature.
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        wrong = {
            "kind": "definite",
            "shown_func": context["resolved_func"],
            "lower_text": "0",
            "upper_text": "1",
            "display_str": "pi/3",
            "raw_result": "pi/3",
            "raw_type": "exact",
            "numeric_value": math.pi / 3,
            "numeric_err": 0.0,
        }
        record = calculation.build_record("exact", wrong, context)
        with (
            patch("fricas_session.fricas_command", return_value=(["fricas"], None)),
            patch("fricas_engine.fricas_definite", return_value="pi/4"),
        ):
            answer = fricas_check.definite_answer(context)
        check = fricas_check.compare(answer, record)
        self.assertEqual(check["state"], "differs")
        self.assertTrue(check["fricas_value"].startswith("0.785398"))
        self.assertTrue(check["shown_value"].startswith("1.04719"))

    def test_definite_chain_no_longer_calls_fricas(self):
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError),
            patch("fricas_engine.fricas_integrate", side_effect=AssertionError("asked")),
            patch("giac_engine.giac_integrate", return_value=None),
            patch("value_recognition.recognize_value", return_value=None),
        ):
            result = calculation.auto_result("exact", context, timeout=None)
        self.assertAlmostEqual(result["numeric_value"], math.pi / 4)

    def test_no_answer_without_fricas(self):
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        with patch("fricas_session.fricas_command", return_value=None):
            self.assertIsNone(fricas_check.definite_answer(context))


@NEEDS_FRICAS
class RealFriCASTests(unittest.TestCase):
    def test_definite_answer_for_arctangent(self):
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        answer = fricas_check.definite_answer(context)
        check = fricas_check.compare(answer, _record("pi/4"))
        self.assertEqual(check["state"], "agrees")

    def test_log_sine_is_no_form_or_agrees(self):
        context = calculation.read_context("log(sin(x))", "", "0", "pi/2")
        answer = fricas_check.definite_answer(context)
        record = _record("-pi*log(2)/2", value=-math.pi * math.log(2) / 2, func="log(sin(x))")
        self.assertIn(fricas_check.compare(answer, record)["state"], ("no_form", "agrees"))

    def test_timeout_is_reported(self):
        context = calculation.read_context("1/(1+x^2)", "", "0", "1")
        with patch("fricas_engine.fricas_definite", side_effect=TimeoutError):
            self.assertEqual(fricas_check.definite_answer(context), {"state": "timeout"})


if __name__ == "__main__":
    unittest.main()
