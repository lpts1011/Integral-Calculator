import math
import threading
import time
import unittest
from unittest.mock import patch

import calculation
from giac_engine import giac_available
from integration_engine import CalculationCancelled
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from result_presenter import build_result_summary, build_symbolic_steps
from root_substitution import substitute_roots
from step_explainer import build_steps_for_record
from symbolic_methods import SymbolicTimeoutError
from value_recognition import _identify, recognize_value

from locales.en import UI
from solving import Rational, simplify

ROOT = "(x^(1/3)-1)^(1/3)"


class ExactAnswers(unittest.TestCase):
    def test_nested_roots_derived_before_recognition(self):
        context = calculation.read_context(ROOT, "", "0", "1")
        with patch("value_recognition.recognize_value") as identify:
            result = calculation.auto_result("exact", context, timeout=None)
            identify.assert_not_called()
        record = calculation.build_record("exact", result, context)
        self.assertEqual((record["raw_type"], record["raw"]), ("exact", "-81/140"))
        self.assertNotIn("note_key", build_result_summary(record)["exact"])
        steps = build_symbolic_steps(record)
        self.assertIn("t^{3}", steps[0]["latex"])
        self.assertIn("u=1-t", steps[2]["latex"])
        self.assertIn(r"\frac{81}{140}", steps[-1]["latex"])
        self.assertIn("Substitute", build_steps_for_record(record))

    def test_affine_substitution_and_back_substitution(self):
        expr = evaluate_symbolic_function("(2*x+1)^(1/3)")
        value, _ = substitute_roots(expr, (x_sym, 0, Rational(7, 2)))
        self.assertEqual(value, Rational(45, 8))
        both = evaluate_symbolic_function("sqrt(2*x+1)+(2*x+1)^(1/3)")
        primitive, steps = substitute_roots(both, x_sym)
        self.assertIn("t^{6}", steps["change"])
        self.assertEqual(simplify(primitive.diff(x_sym) - both), 0)

    def test_reject_crossing_and_unrelated_bases(self):
        for text in ("sqrt(x)", "sqrt(x+2)+sqrt(x+3)", "x^(1/101)"):
            expr = evaluate_symbolic_function(text)
            self.assertIsNone(substitute_roots(expr, (x_sym, -1, 1)))

    def test_identify_simple_forms(self):
        for f, v, expected in [
            ("1/(1+x^2)", math.pi / 4, "pi/4"),
            ("ln(1+x)", 2 * math.log(2) - 1, "2*ln(2)-1"),
            ("-(1-x^(1/3))^(1/3)", -81 / 140, "-81/140"),
        ]:
            with self.subTest(f=f):
                raw = _identify(f, "0", "1", v)
                self.assertEqual(
                    simplify(parse_input_to_solving(raw) - parse_input_to_solving(expected)), 0
                )

    def test_no_unreliable_identification(self):
        for f, v in [
            ("sin(x^2)", 0.3102683017233811),
            ("exp(-x^2)", 0.746824132812427),
            ("sin(x^2+x)", 0.4567123456),
        ]:
            self.assertIsNone(_identify(f, "0", "1", v))
        # The two sums disagree, and still do on the second try with more nodes.
        with patch("mpmath.mp.quad", side_effect=[(1, 0), (1.00001, 0)] * 2):
            self.assertIsNone(_identify("x", "0", "1", 1))

    def test_fallback_preserves_value_and_provenance(self):
        # Match desktop startup. On Windows a cold spawn and the initial
        # imports can consume the entire optional recognition budget.
        from symbolic_service import warm_up

        warm_up()
        for path, text, hi, v in [
            ("exact", ROOT, "1", -81 / 140),
            ("improper", "1/(1+x^2)", "inf", math.pi / 2),
        ]:
            context = calculation.read_context(text, "", "0", hi)
            with (
                patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()),
                patch("giac_engine.giac_integrate", return_value=None),
                patch("fricas_engine.fricas_integrate", return_value=None),
                patch("rule_answers.ask", return_value=None),
            ):
                out = calculation.auto_result(path, context, timeout=None)
            record = calculation.build_record(path, out, context)
            self.assertEqual(record["raw_type"], "recognized")
            self.assertAlmostEqual(record["numeric_value"], v)
            self.assertEqual(build_result_summary(record)["exact"]["note_key"], "recognized_note")
            self.assertIn(UI["recognized_note"], build_steps_for_record(record))
            # A derivation proves the value that was recognised by its digits.
            self.assertEqual(build_symbolic_steps(record)[-1]["key"], "step_simplify")
        catalan = record | {"func": "atan(x)/x", "resolved_func": "atan(x)/x", "raw": "Catalan"}
        catalan |= {"type": "definite", "upper": "1", "numeric_value": 0.915965594177219}
        self.assertEqual([s["key"] for s in build_symbolic_steps(catalan)], ["step_recognized"])

    def test_timeout_and_cancel(self):
        ctx = calculation.read_context("sin(x^2)", "", "0", "1")
        with patch("value_recognition.BUDGET_SECONDS", 0.03):
            start = time.monotonic()
            self.assertIsNone(recognize_value(ctx, 0.3102683017233811))
            self.assertLess(time.monotonic() - start, 1.5)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(CalculationCancelled):
            recognize_value(ctx, 0.3102683017233811, cancel)


class SignedRootIntervals(unittest.TestCase):
    def test_steps_when_an_odd_root_changes_sign(self):
        for text, lo, hi, antiderivative in [
            ("x^(1/3)", "-1", "8", r"x^{\frac{4}{3}}"),
            ("x^(1/9) - cos(x)", "-2", "1", r"x^{\frac{10}{9}}"),
            ("1/x^(1/3)", "-1", "8", r"x^{\frac{2}{3}}"),
        ]:
            with self.subTest(text=text):
                context = calculation.read_context(text, "", lo, hi)
                result = calculation.auto_result("exact", context, timeout=None)
                record = calculation.build_record("exact", result, context)
                steps = build_symbolic_steps(record)
                self.assertTrue(steps)
                primitive = next(step for step in steps if step["key"] == "step_antiderivative")
                self.assertIn(antiderivative, primitive["latex"])
                self.assertNotIn("sign", " ".join(step["latex"] for step in steps))
                self.assertNotIn("not available", build_steps_for_record(record))

    def test_graph_label_uses_the_typed_roots(self):
        from plot_utils import format_plot_expression

        context = calculation.read_context("x^(1/3) - cos(x)", "", "-2", "1")
        label = format_plot_expression(context["resolved_func"])
        self.assertNotIn("sign", label)
        self.assertNotIn("Abs", label)
        self.assertIn("x^(1/3)", label)

    def test_root_of_a_root_is_one_root(self):
        # (x^(1/3))^(1/3) is the real x^(1/9); on [-2, 1] it changes sign.
        from solving import Integer, real_root, sin

        expected = Rational(9, 10) - Rational(9, 5) * real_root(2, 9) - sin(1) - sin(2)
        for text in ("(x^(1/3))^(1/3) - cos(x)", "(x^(1/3))^(2/3) + (x^(1/5))^(1/3)"):
            with self.subTest(text=text):
                context = calculation.read_context(text, "", "-2", "1")
                self.assertNotIn("Abs(sign", context["resolved_func"])
                self.assertNotIn("sign(Abs", context["resolved_func"])
        context = calculation.read_context("(x^(1/3))^(1/3) - cos(x)", "", "-2", "1")
        result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "exact")
        actual = parse_input_to_solving(result["raw_result"])
        self.assertEqual(simplify(actual - expected), Integer(0))
        self.assertAlmostEqual(result["numeric_value"], -2.79487594164, places=9)
        record = calculation.build_record("exact", result, context)
        self.assertTrue(build_symbolic_steps(record))

    def test_varied_bounds_and_reversed_orientation(self):
        from solving import Integer, real_root

        for lo, hi, expected in [
            (-1, 1, -99 * real_root(2, 3) / 70),
            (0, 8, Rational(36, 7)),
            (-8, 8, (801 - 1107 * real_root(3, 3)) / 140),
        ]:
            for left, right, sign in [(lo, hi, 1), (hi, lo, -1)]:
                with self.subTest(lower=left, upper=right):
                    context = calculation.read_context(ROOT, "", str(left), str(right))
                    result = calculation.auto_result("exact", context, timeout=None)
                    self.assertEqual(result["raw_type"], "exact")
                    actual = parse_input_to_solving(result["raw_result"])
                    self.assertEqual(simplify(actual - sign * expected), Integer(0))
                    self.assertAlmostEqual(
                        result["numeric_value"], float(sign * expected), places=8
                    )
                    self.assertTrue(result["substitution"])

    def test_fifth_root_and_affine_shift(self):
        from solving import Integer

        for text, lo, hi in [
            ("(x^(1/5)-1)^(1/3)", -1, 1),
            ("((2*x+1)^(1/3)-1)^(1/3)", -1, 0),
        ]:
            context = calculation.read_context(text, "", str(lo), str(hi))
            expr = evaluate_symbolic_function(context["resolved_func"])
            found = substitute_roots(expr, (x_sym, Integer(lo), Integer(hi)))
            self.assertIsNotNone(found)
            from symbolic_methods import numerical_fallback

            value, _ = numerical_fallback(context["resolved_func"], str(lo), str(hi))
            self.assertAlmostEqual(float(found[0]), value, places=7)

    def test_decimal_bounds_and_steps(self):
        context = calculation.read_context(ROOT, "", "0.5", "2")
        result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "exact")
        self.assertAlmostEqual(result["numeric_value"], 0.2799037010514268, places=9)

        context = calculation.read_context(ROOT, "", "-1", "1")
        result = calculation.auto_result("exact", context, timeout=None)
        record = calculation.build_record("exact", result, context)
        steps = build_symbolic_steps(record)
        self.assertTrue(steps)
        self.assertNotIn("not available", str(build_steps_for_record(record)).lower())


@unittest.skipUnless(giac_available(), "Giac is not installed")
def setUpModule():
    if giac_available():
        # The first run after installing the wheel loads the libraries cold.
        from giac_engine import warm_up_giac

        warm_up_giac()


class GiacFallback(unittest.TestCase):
    def test_cube_root_indefinite_now_exact(self):
        context = calculation.read_context(ROOT, "", "", "")
        # Option B asks FriCAS before Giac; this test is about the Giac step.
        with patch("fricas_engine.fricas_integrate", return_value=None):
            result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "exact")
        self.assertEqual(result.get("exact_source"), "giac")
        record = calculation.build_record("exact", result, context)
        self.assertEqual(record["exact_source"], "giac")
        self.assertEqual(record["type"], "indefinite")
        self.assertTrue(record["display_value"].endswith("+ C"))
        self.assertEqual(build_result_summary(record)["exact"]["note_key"], "giac_note")

    def test_sqrt_tan_definite(self):
        context = calculation.read_context("sqrt(tan(x))", "", "0", "pi/4")
        result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "exact")
        self.assertAlmostEqual(result["numeric_value"], 0.4874954944, places=8)
        record = calculation.build_record("exact", result, context)
        self.assertEqual(record["exact_source"], "giac")

    def test_improper_from_giac(self):
        context = calculation.read_context("sqrt(x)*exp(-x)", "", "0", "inf")
        with patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()):
            out = calculation.auto_result("improper", context, timeout=None)
        record = calculation.build_record("improper", out, context)
        self.assertEqual(record["exact_source"], "giac")
        self.assertEqual(record["raw_type"], "exact")
        self.assertAlmostEqual(record["numeric_value"], math.sqrt(math.pi) / 2, places=8)

    def test_sympy_answers_skip_giac(self):
        with patch("giac_engine.giac_integrate") as giac:
            for text, lo, hi in [("x^2", "0", "3"), ("sin(x^2)", "0", "1")]:
                context = calculation.read_context(text, "", lo, hi)
                result = calculation.auto_result("exact", context, timeout=None)
                self.assertEqual(result["raw_type"], "exact")
            giac.assert_not_called()

    def test_order_before_recognition(self):
        context = calculation.read_context("sqrt(1-x^2)", "", "0", "1")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()),
            patch("giac_engine.giac_integrate", return_value="pi/4") as giac,
            patch("value_recognition.recognize_value") as recognize,
        ):
            out = calculation.auto_result("exact", context, timeout=None)
        giac.assert_called_once()
        recognize.assert_not_called()
        record = calculation.build_record("exact", out, context)
        self.assertEqual((record["exact_source"], record["raw"]), ("giac", "pi/4"))

    def test_giac_value_must_match_the_quadrature(self):
        context = calculation.read_context("sqrt(tan(x))", "", "0", "pi/4")
        with patch("giac_engine.giac_integrate", return_value="7"):
            result = calculation.auto_result("exact", context, timeout=None)
        self.assertNotEqual(result.get("exact_source"), "giac")
        context = calculation.read_context("sqrt(x)*exp(-x)", "", "0", "inf")
        with (
            patch("calculation.exact_attempt", side_effect=SymbolicTimeoutError()),
            patch("giac_engine.giac_integrate", return_value="7"),
        ):
            out = calculation.auto_result("improper", context, timeout=None)
        self.assertNotEqual(out.get("exact_source"), "giac")

    def test_divergent_stays_divergent(self):
        context = calculation.read_context("1/x", "", "-1", "1")
        result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "divergent")
        self.assertNotEqual(result.get("exact_source"), "giac")

    def test_parameters_and_decimal_bounds(self):
        context = calculation.read_context("sqrt(a*tan(x))", "a=1", "0", "pi/4")
        result = calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["raw_type"], "exact")
        self.assertAlmostEqual(result["numeric_value"], 0.4874954944, places=8)

        context = calculation.read_context("sqrt(tan(x))", "", "0.1", "0.5")
        result = calculation.auto_result("exact", context, timeout=None)
        from symbolic_methods import numerical_fallback

        value, _ = numerical_fallback("sqrt(tan(x))", "0.1", "0.5")
        self.assertAlmostEqual(result["numeric_value"], value, places=8)

    def test_steps_and_history_note(self):
        context = calculation.read_context("sqrt(tan(x))", "", "0", "pi/4")
        result = calculation.auto_result("exact", context, timeout=None)
        record = calculation.build_record("exact", result, context)
        self.assertEqual([s["key"] for s in build_symbolic_steps(record)], ["step_giac"])
        self.assertIn(UI["giac_note"], build_steps_for_record(record))
        self.assertEqual(UI["giac_note"], "Exact result from Giac.")
        self.assertEqual(UI["step_giac"], "Integrated by Giac")


class RealValueTests(unittest.TestCase):
    """A form that is not real cannot be the value of a real integral."""

    def test_a_complex_form_is_not_shown_as_the_exact_value(self):
        import math

        from symbolic_methods import compute_tab1_result

        result = compute_tab1_result("log(x)/(1+x)", "0", "1", timeout=0)
        # SymPy's form has a spurious imaginary part; its real part is the value.
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "-pi**2/12"))
        self.assertAlmostEqual(result["numeric_value"], -(math.pi**2) / 12, places=9)

    def test_a_complex_form_with_a_wrong_real_part_gives_the_number(self):
        from unittest.mock import patch

        import symbolic_methods

        from solving import I, pi

        with patch.object(symbolic_methods, "safe_integrate", return_value=pi + I):
            result = symbolic_methods._compute_tab1_result_direct("log(x)/(1+x)", "0", "1")
        self.assertEqual(result["raw_type"], "unevaluated")
        self.assertAlmostEqual(result["numeric_value"], -0.822467033424, places=9)

    def test_a_complex_improper_form_is_not_exact(self):
        from unittest.mock import patch

        import symbolic_methods

        from solving import I, pi

        with patch.object(symbolic_methods, "safe_integrate", return_value=2 * pi + I):
            result = symbolic_methods._compute_general_integral_direct("1/(1+x^2)", "-oo", "oo")
        self.assertEqual(result["type"], "unevaluated")

    def test_a_complex_integrand_keeps_its_exact_value(self):
        from symbolic_methods import compute_tab1_result

        result = compute_tab1_result("sqrt(x)", "-1", "0", timeout=0)
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "2*I/3"))
