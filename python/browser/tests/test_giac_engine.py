"""Giac in the calculator: its language, its answers, and what happens without it."""

import time
import unittest
from unittest.mock import patch

import engine_choice
import giac_engine
import giac_process
import integral_dispatcher
import web_api
from giac_engine import from_giac, giac_integral, to_giac
from mpmath import mp
from parser_utils import evaluate_symbolic_function, x_sym
from real_roots import real_odd_roots

from solving import E, Float, Rational, erf, lambdify, pi, real_root, simplify, sqrt, zeta
from solving.parsing.solving_parser import parse_expr
from tests import giac_host

ROOT = "(x^(1/3)-1)^(1/3)"


def solve(function, lower="", upper="", engine="auto"):
    started = web_api.start(
        {"function": function, "lower": lower, "upper": upper, "engine": engine}
    )
    return web_api.exact(started["context"], started["path"])


class LanguageTests(unittest.TestCase):
    def test_odd_roots_are_surds(self):
        def text(function):
            return to_giac(evaluate_symbolic_function(function)).replace(" ", "")

        self.assertIn("surd(surd(x,3)-1,3)", text(ROOT))
        self.assertIn("1/surd(x,3)^2", text("x^(-2/3)"))
        self.assertEqual(text("log(x)"), "ln(x)")

    def test_even_root_powers_are_grouped(self):
        # Giac reads a^b^c as a^(b^c), so the root is grouped before the power.
        x = evaluate_symbolic_function("x")
        self.assertEqual(to_giac(x ** Rational(3, 4)).replace(" ", ""), "((x)^(1/4))^3")
        self.assertEqual(to_giac(x ** Rational(-3, 4)).replace(" ", ""), "1/((x)^(1/4))^3")

    def test_answers_are_read(self):
        self.assertEqual(from_giac("-99/70*surd(2,3)"), -99 * real_root(2, 3) / 70)
        self.assertEqual(simplify(from_giac("1/2*sqrt(pi)*erf(1)") - sqrt(pi) * erf(1) / 2), 0)
        self.assertEqual(from_giac("e^2"), E**2)
        self.assertEqual(from_giac("2*Zeta(3)"), 2 * zeta(3))

    def test_what_is_no_answer(self):
        for text in ("undef", "?", "integrate(f(x),x,0,1)", "rootof([1],[2])", "foo bar (", ""):
            with self.subTest(text=text):
                self.assertIsNone(from_giac(text))


class CheckTests(unittest.TestCase):
    """Whatever Giac says, only a checked answer is shown."""

    def says(self, text):
        return patch("giac_process._run", lambda command, seconds: text)

    def test_wrong_answers_are_refused(self):
        with self.says("x^2"):
            self.assertIsNone(giac_integral(ROOT, "", ""))
            self.assertEqual(solve("1/(x^8+1)", engine="giac")["model"]["exact"].get("latex"), None)
            self.assertNotEqual(solve("1/(x^8+1)")["model"]["exact"].get("note_key"), "giac_note")
        for wrong in ("81/280+81*i*sqrt(3)/280", "1/2", "0.4872"):
            with self.subTest(wrong=wrong), self.says(wrong):
                self.assertIsNone(giac_integral(ROOT, "0", "1"))

    def test_too_slow(self):
        with self.says(giac_process.TIMED_OUT):
            self.assertIsNone(giac_engine.run_giac("1"))
            with self.assertRaises(TimeoutError):
                giac_engine.run_giac("1", report_timeout=True)
            self.assertIn("exact", solve("1/(x^8+1)")["model"])

    def test_without_giac(self):
        with patch("giac_process._run", None):
            self.assertFalse(engine_choice.engine_available("giac"))
            self.assertIsNone(giac_engine.giac_integrate({}))
            self.assertIn("exact", solve("1/(x^8+1)")["model"])
            _, rows = integral_dispatcher.run_compare(
                "exact", web_api.start({"function": "x"})["context"], timeout=None
            )
            self.assertEqual(rows[-1][1]["engine_failure"], "unavailable")


class AnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        before = giac_process._run
        cls.addClassCleanup(giac_process.connect, before)
        if not giac_host.connect():
            raise unittest.SkipTest("Node.js runs the browser's Giac")

    def test_what_the_others_do_not_find(self):
        for function in ("1/(x^8+1)", "1/(x^6+x^3+1)", "1/(x^12+1)"):
            with self.subTest(function):
                result = solve(function)
                self.assertEqual(result["model"]["exact"]["note_key"], "giac_note")
                self.assertNotIn("I", str(result["display"]).replace("Piecewise", ""))
                form = parse_expr(giac_integral(function, "", ""))
                slope = lambdify(x_sym, form, "mpmath")
                wanted = lambdify(x_sym, evaluate_symbolic_function(function), "mpmath")
                with mp.workdps(30):
                    for point in (-1.7, 0.3, 2.2):
                        found = mp.diff(slope, mp.mpf(point))
                        self.assertAlmostEqual(float(found), float(wanted(mp.mpf(point))), 9)

    def test_an_answer_is_not_lost_to_its_steps(self):
        """Giac needs a moment for this one, the textbook rules find no end."""
        started = web_api.start({"function": "x^3/(x^10+1)", "limit_seconds": 8})
        begun = time.monotonic()
        result = web_api.exact(started["context"], started["path"])
        self.assertLess(time.monotonic() - begun, 7)
        self.assertEqual(result["model"]["exact"]["note_key"], "giac_note")
        self.assertIn("step_giac", [step["key"] for step in result["steps"]])
        self.assertTrue(result["lesson_pending"])

    def test_a_long_derivation_can_follow_the_answer(self):
        started = web_api.start({"function": "sin(x)^5*cos(2x)^3", "limit_seconds": 2})
        with patch("integral_dispatcher._lesson_seconds", return_value=0.2):
            result = web_api.exact(started["context"], started["path"])
        self.assertTrue(result["lesson_pending"])
        self.assertIn("latex", result["model"]["exact"])
        lesson = web_api.alternatives(lesson=True)
        self.assertGreater(len(lesson[0]["steps"]), 20)

    def test_the_answer_does_not_wait_for_steps_that_may_not_exist(self):
        """The rules look for seconds and find none; the answer was there before."""
        request = {"function": "ln(x)/(1+x)", "lower": "0", "upper": "1", "limit_seconds": 8}
        started = web_api.start({**request, "steps_later": True})
        with patch("web_api._left_for_steps", return_value=0.05):
            result = web_api.exact(started["context"], started["path"])
        self.assertEqual(result["model"]["exact"]["latex"], r"- \frac{\pi^{2}}{12}")
        self.assertTrue(result["lesson_pending"] and result["can_extend"])
        self.assertEqual(result["steps"], [])
        # Canvas shows all at once and asks for nothing later.
        plain = web_api.start(request)
        self.assertFalse(web_api.exact(plain["context"], plain["path"])["lesson_pending"])

    def test_late_steps_have_their_own_time(self):
        started = web_api.start({"function": "x*e^x", "steps_later": True, "limit_seconds": 8})
        web_api.exact(started["context"], started["path"])
        with patch("web_api.build_methods", return_value=[]) as build:
            web_api.alternatives(lesson=True)
            web_api.alternatives()
        late, others = (call.kwargs["seconds"] for call in build.call_args_list)
        self.assertGreater(late, web_api.STEP_SECONDS)
        self.assertIsNone(others)

    def test_definite_values(self):
        self.assertEqual(
            solve("x^2/(e^x-1)", "0", "inf")["model"]["exact"]["note_key"], "giac_note"
        )
        self.assertEqual(
            simplify(from_giac(giac_integral(ROOT, "-1", "1")) + 99 * real_root(2, 3) / 70), 0
        )
        value = from_giac(giac_integral("sqrt(x)*exp(-x)", "0", "inf"))
        self.assertEqual(simplify(value - sqrt(pi) / 2), 0)
        form = giac_integral("sqrt(tan(x))", "0.1", "0.5")
        self.assertFalse(parse_expr(form).has(Float))
        self.assertAlmostEqual(float(parse_expr(form).evalf()), 0.2190407530765168, places=12)

    def test_known_constants_are_shown(self):
        for engine in ("auto", "giac"):
            with self.subTest(engine):
                exact = solve("x^2/(e^x-1)", "0", "inf", engine)["model"]["exact"]
                self.assertEqual(exact.get("latex"), r"2 \zeta\left(3\right)")

    def test_a_long_value_leaves_the_number_to_the_page(self):
        long = "+".join(f"sqrt({n})" for n in range(2, 30))
        shown = {"kind": "definite", "raw_type": "unevaluated", "numeric_value": 1.0}
        with patch("giac_engine.giac_integrate", return_value=long):
            self.assertIsNone(integral_dispatcher._giac_value("exact", {}, shown))

    def test_real_cube_roots(self):
        text = giac_integral(ROOT, "", "")
        for unwanted in ("Piecewise", "sign", "Abs"):
            self.assertNotIn(unwanted, text)
        real = lambdify(x_sym, real_odd_roots(from_giac(text), -0.7, 2), "mpmath")
        with mp.workdps(30):
            for point in (-0.7, 0.4, 2):
                expected = float(real_root(real_root(point, 3) - 1, 3))
                self.assertAlmostEqual(float(mp.diff(real, mp.mpf(point))), expected, 8)

    def test_the_textbook_steps_come_first(self):
        self.assertNotEqual(solve("x*e^x")["model"]["exact"].get("note_key"), "giac_note")
        self.assertGreater(len(solve("x*e^x")["methods"][0]["steps"]), 2)

    def test_alone_and_compared(self):
        alone = solve("1/(x^8+1)", engine="giac")
        self.assertIn("latex", alone["model"]["exact"])
        started = web_api.start({"function": "x^2", "lower": "0", "upper": "1"})
        compared = web_api.compare(started["context"], started["path"])
        self.assertEqual(
            [row[0] for row in compared["rows"]], ["SymPy", "Rubi rules", "FriCAS", "Giac"]
        )
        self.assertEqual(
            [row[2] for row in compared["rows"]],
            ["verified", "verified", "unavailable", "verified"],
        )
        self.assertIn("3 engines agree", compared["summary"])

    def test_poles_and_divergence_stay_what_they_are(self):
        for function, lower, upper in (
            ("1/x", "-1", "1"),
            ("1/x", "1", "inf"),
            ("tan(x)", "0", "pi"),
        ):
            with self.subTest(function, lower=lower):
                shown = solve(function, lower, upper)["model"]["result"]
                self.assertEqual(shown.get("text_key"), "divergent")


if __name__ == "__main__":
    unittest.main()
