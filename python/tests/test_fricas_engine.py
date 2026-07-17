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
            patch("rule_answers.ask", return_value=None),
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
        # Definite integrals no longer ask FriCAS in the chain (see test_fricas_check).
        for text, lower, upper, path, expected in [
            ("x*exp(x)", "", "", "exact", "(x - 1)*exp(x)"),
        ]:
            with (
                self.subTest(text=text),
                patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError),
                patch("giac_engine.giac_integrate", return_value=None),
                patch("rule_answers.ask", return_value=None),
                # Option B: the teaching rules answer x*exp(x) before FriCAS is asked.
                patch("calculation._derive_lesson", return_value=None),
            ):
                context = calculation.read_context(text, "", lower, upper)
                result = calculation.auto_result(path, context, timeout=None)
                record = calculation.build_record(path, result, context)
                self.assertEqual((record["exact_source"], record["raw"]), ("fricas", expected))
                self.assertEqual(build_result_summary(record)["exact"]["note_key"], "fricas_note")
                rules = {
                    "x*exp(x)": "step_parts_formula",
                }
                self.assertIn(rules[text], [step["key"] for step in build_symbolic_steps(record)])

    @unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")
    def test_rejects_pole_as_exact_value(self):
        context = calculation.read_context("1/x", "", "-1", "1")
        self.assertIsNone(fricas_engine.fricas_integrate(context))


NEEDS_FRICAS = unittest.skipUnless(fricas_engine.fricas_command(), "FriCAS is unavailable")


def _checked(func_text, text):
    from answer_checks import antiderivative_matches
    from parser_utils import evaluate_symbolic_function
    from real_roots import real_odd_roots

    form = evaluate_symbolic_function(text)
    return antiderivative_matches(
        evaluate_symbolic_function(func_text), real_odd_roots(form, -2.3, 2.9)
    )


class FriCASAnswerTests(unittest.TestCase):
    def test_names_map_to_sympy_functions(self):
        from answer_checks import antiderivative_matches
        from parser_utils import x_sym

        from solving import Ci, Ei, Si, erf, erfi, li, polylog, sin

        fresnel = fricas_engine.from_fricas("fresnelS(x*(2/pi())^(1/2))/((2/pi())^(1/2))")
        self.assertTrue(antiderivative_matches(sin(x_sym**2), fresnel))
        dilog = fricas_engine.from_fricas("dilog(x+1)")
        self.assertAlmostEqual(
            complex(dilog.subs(x_sym, 0.3).evalf(25)),
            complex(polylog(2, -0.3).evalf(25)),
            places=20,
        )
        for name, function in (
            ("Ei", Ei),
            ("li", li),
            ("Si", Si),
            ("Ci", Ci),
            ("erf", erf),
            ("erfi", erfi),
        ):
            with self.subTest(name=name):
                self.assertEqual(fricas_engine.from_fricas(f"{name}(x)"), function(x_sym))

    def test_unknown_names_are_dropped(self):
        for text in (
            "ellipticF(x,2)",
            "kelvinBer(0,x)",
            "integral(log(x)/(x+1),x::Symbol)",
            "%i*x",
        ):
            with self.subTest(text=text):
                self.assertIsNone(fricas_engine.from_fricas(text))

    @NEEDS_FRICAS
    def test_odd_roots_are_sent_and_checked_on_the_real_branch(self):
        answered = 0
        for text in ("(x^(1/3)-1)^(1/3)", "x^(1/5)/(1+x)", "tan(x)^(1/3)", "x^(1/3)"):
            with self.subTest(text=text):
                func = calculation.read_context(text, "", "", "")["resolved_func"]
                form = fricas_engine.fricas_antiderivative(func)
                if form is not None:
                    answered += 1
                    self.assertTrue(_checked(func, form))
        # x^(1/3) at least must now come back (it used to be refused unsent).
        self.assertGreaterEqual(answered, 1)

    @NEEDS_FRICAS
    def test_short_domain_answer_is_accepted(self):
        self.assertIn("asin", fricas_engine.fricas_antiderivative("asin(x)"))

    @NEEDS_FRICAS
    def test_special_function_answer_is_accepted(self):
        self.assertIn("fresnels", fricas_engine.fricas_antiderivative("sin(x**2)"))

    @NEEDS_FRICAS
    def test_definite_by_own_subtraction(self):
        from parser_utils import evaluate_symbolic_function

        value = fricas_engine.fricas_definite("sqrt(tan(x))", "0", "pi/4")
        self.assertAlmostEqual(float(evaluate_symbolic_function(value).evalf()), 0.4874954944, 10)
        reverse = fricas_engine.fricas_definite("1/(1+x^2)", "1", "0")
        self.assertAlmostEqual(float(evaluate_symbolic_function(reverse).evalf()), -math.pi / 4, 12)

    @NEEDS_FRICAS
    def test_jump_inside_the_interval_is_rejected(self):
        from parser_utils import evaluate_symbolic_function

        wanted = 2 * math.pi / math.sqrt(3)
        form = fricas_engine.fricas_definite("1/(2+cos(x))", "0", "2*pi")
        if form is not None:
            agrees = calculation._matches_the_number("exact", {"numeric_value": wanted}, form)
            value = float(evaluate_symbolic_function(form).evalf())
            self.assertEqual(agrees, abs(value - wanted) < 1e-9)
        self.assertFalse(calculation._matches_the_number("exact", {"numeric_value": wanted}, "0"))
