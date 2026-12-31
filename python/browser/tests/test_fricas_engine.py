"""FriCAS in the calculator: its answers, its check of definite integrals, and what
happens before it is loaded and without it."""

import json
import math
import time
import unittest
from unittest.mock import patch

import engine_choice
import fricas_check
import fricas_engine
import fricas_session
import giac_process
import solve_api
import web_api
from fricas_session import FriCASSession
from integration_engine import FriCASNotLoaded

from tests import fricas_host


def solve(function, lower="", upper="", engine="auto", **more):
    started = web_api.start(
        {"function": function, "lower": lower, "upper": upper, "engine": engine, **more}
    )
    return started["context"], web_api.exact(started["context"], started["path"])


class FriCASCase(unittest.TestCase):
    """Leaves the connection as it was."""

    def setUp(self):
        session, can_load = fricas_session._session, fricas_session._can_load
        self.addCleanup(setattr, fricas_session, "_session", session)
        self.addCleanup(setattr, fricas_session, "_can_load", can_load)


class SessionTests(FriCASCase):
    def test_a_failed_integral_never_shows_an_earlier_answer(self):
        values = {}

        def run(line, _seconds):
            """Like FriCAS: after a failed assignment the name still has its old value."""
            if ":=" in line:
                name, value = line.rstrip(";").split(" := ")
                if value != "fails":
                    values[name] = value
                return "\n"
            name = line.removeprefix("unparse(").removesuffix("::InputForm)")
            return f'   (3)  "{values.get(name, name)}"\n   Type: String\n'

        session = FriCASSession(run)
        self.assertEqual(session.evaluate(["x^2"]), "x^2")
        self.assertIsNone(session.evaluate(["fails"]))

    def test_long_answers_are_joined_and_errors_are_no_answers(self):
        session = FriCASSession(
            lambda line, _: '  (2)\n  "x^2+\n  3"\n' if "unparse" in line else ""
        )
        self.assertEqual(session.evaluate(["f"]), "x^2+3")
        self.assertIsNone(FriCASSession(lambda *_: None).evaluate(["f"]))
        with self.assertRaises(TimeoutError):
            FriCASSession(lambda *_: fricas_session.TIMED_OUT).evaluate(["f"])

    def test_what_is_no_answer(self):
        for text in ("[1,2]", "failed", "r7", "1.0E3", "rootOf(x^2+1)"):
            with self.subTest(text=text):
                self.assertIsNone(fricas_engine.from_fricas(text))
        self.assertEqual(str(fricas_engine.from_fricas("pi()/4")), "pi/4")


class LoadingTests(FriCASCase):
    def test_the_page_is_asked_to_load_it(self):
        fricas_session.connect(None)
        fricas_session.allow_loading(True)
        with self.assertRaises(FriCASNotLoaded):
            fricas_session.default_session()
        context, answer = solve("1/(1+x^2)", "0", "1", "fricas")
        self.assertEqual(answer["needs"], "fricas")
        self.assertEqual(solve_api.exact(context, "exact")["needs"], "fricas")
        self.assertEqual(web_api.check_with_fricas(context, {}), {"needs": "fricas"})

    def test_the_second_call_goes_on_where_the_first_stopped(self):
        """Otherwise a slow computer does everything twice within one time limit."""
        fricas_session.connect(None)
        fricas_session.allow_loading(True)
        context = web_api.start({"function": "x/(e^x-1)", "limit_seconds": 8})["context"]
        first = web_api.exact(context, "exact")
        self.assertEqual((first["needs"], first["again"]["only_fricas"]), ("fricas", True))
        with (
            patch("integral_dispatcher._teaching", side_effect=AssertionError("again")),
            patch("integral_dispatcher.own_answer", side_effect=AssertionError("again")),
            patch("fricas_engine.fricas_integrate", return_value="x**2"),
        ):
            second = web_api.exact({**context, **first["again"]}, "exact")
        self.assertEqual(second["model"]["exact"]["note_key"], "fricas_note")

    def test_common_integrals_do_not_need_it(self):
        fricas_session.connect(None)
        fricas_session.allow_loading(True)
        for case in (("x*exp(x)",), ("x^2", "0", "1"), ("exp(-x^2)", "0", "oo")):
            with self.subTest(case=case):
                self.assertNotIn("needs", solve(*case)[1])

    def test_without_it_everything_else_works(self):
        fricas_session.connect(None)
        fricas_session.allow_loading(False)
        context, answer = solve("x^2", "0", "1")
        self.assertEqual(answer["plain"], "1/3")
        self.assertIsNone(web_api.check_with_fricas(context, answer["shown"]))
        rows = {row[0]: row[2] for row in web_api.compare(context, "exact")["rows"]}
        self.assertEqual(rows["FriCAS"], "unavailable")


class CompareTests(unittest.TestCase):
    @staticmethod
    def record(raw, raw_type="exact", value=math.pi / 4, kind="definite"):
        return {
            "type": kind,
            "resolved_func": "1/(1+x**2)",
            "lower": "0",
            "upper": "1",
            "raw": raw,
            "raw_type": raw_type,
            "numeric_value": value,
        }

    def test_verdicts(self):
        for form, record, state in (
            ("pi/4", self.record("pi/4"), "agrees"),
            ("atan(1/2) + atan(1/3)", self.record("pi/4"), "agrees"),
            ("pi/4", self.record("", "unevaluated"), "found"),
            ("pi/4", self.record("pi/4", "recognized"), "agrees"),
            ("pi/4 + 1/10**15", self.record("pi/4"), "differs"),
            ("7", self.record("pi/4"), "no_form"),
            ("1", self.record("1", value=None, kind="improper"), "agrees"),
        ):
            with self.subTest(form=form, raw=record["raw"]):
                self.assertEqual(fricas_check.compare({"form": form}, record)["state"], state)


class RealFriCASTests(FriCASCase):
    @classmethod
    def setUpClass(cls):
        if not fricas_host.connect():
            raise unittest.SkipTest("Node.js is needed for FriCAS")
        cls.addClassCleanup(fricas_session.connect, None)

    def test_alone(self):
        self.assertEqual(solve("x^2", "0", "1", "fricas")[1]["plain"], "1/3")
        self.assertIn("log(x)", solve("log(x)", engine="fricas")[1]["plain"])

    def test_auto_asks_it_when_the_others_have_no_answer(self):
        with (
            patch("integral_dispatcher._teaching", return_value=None),
            patch("integral_dispatcher.own_answer", return_value=None),
            patch("integral_dispatcher._giac_primitive", return_value=None),
            patch("calculation.exact_attempt", side_effect=ValueError),
        ):
            context = web_api.start({"function": "x*exp(x)"})["context"]
            with self.assertRaises(ValueError):  # SymPy's quick look fails here.
                web_api.calculation.auto_result("exact", context, timeout=None)
            with patch("calculation.exact_attempt", return_value={}):
                result = web_api.calculation.auto_result("exact", context, timeout=None)
        self.assertEqual(result["exact_source"], "fricas")

    def test_it_agrees(self):
        for case in (("1/(1+x^2)", "0", "1"), ("exp(-x)*sin(3*x)", "0", "pi"), ("x^2", "2", "0")):
            with self.subTest(case=case):
                context, answer = solve(*case)
                # As the page has it: only JSON.
                shown = json.loads(json.dumps(answer["shown"]))
                self.assertEqual(web_api.check_with_fricas(context, shown)["state"], "agrees")

    def test_limits_at_singular_and_infinite_ends(self):
        for case, value in ((("log(x)", "0", "1"), "-1"), (("x*exp(-x)", "0", "oo"), "1")):
            with self.subTest(case=case):
                self.assertEqual(fricas_engine.fricas_definite(*case), value)

    def test_divergence(self):
        context, answer = solve("1/x", "0", "1")
        check = web_api.check_with_fricas(context, answer["shown"])
        self.assertIn(check["state"], ("agrees_diverges", "no_finite"))

    def test_it_completes_a_number(self):
        context = web_api.start({"function": "1/(1+x^2)", "lower": "0", "upper": "1"})["context"]
        answer = web_api.fallback(context, "exact")
        check = web_api.check_with_fricas(context, answer["shown"])
        self.assertTrue(check["fills"])
        self.assertEqual(check["result"]["plain"], "pi/4")
        self.assertEqual(check["result"]["model"]["exact"]["note_key"], "fricas_note")

    def test_its_value_is_not_lost_to_the_steps(self):
        """No textbook rule solves these, and the search for one took 25 s."""
        context, answer = solve("atan(x)^2*x/(1+x^2)^3", "0", "1", limit_seconds=8)
        begun = time.monotonic()
        with patch("web_api.FILL_STEPS_SECONDS", 0.3):
            check = web_api.check_with_fricas(context, answer["shown"])
        self.assertLess(time.monotonic() - begun, 8)
        self.assertTrue(check["fills"])
        self.assertEqual([step["key"] for step in check["result"]["steps"]], ["step_fricas"])

    def test_the_comparison_has_all_four(self):
        self.addCleanup(giac_process.connect, giac_process._run)
        giac_process.connect(None)
        context = web_api.start({"function": "x^2", "lower": "0", "upper": "1"})["context"]
        table = web_api.compare(context, "exact")
        self.assertIn("3 engines agree (SymPy, Rubi rules, FriCAS)", table["summary"])
        self.assertEqual(engine_choice.SYMBOLIC_ENGINES, ("sympy", "rubi", "fricas", "giac"))

    def test_a_hard_one_stops_in_time_and_the_next_one_works(self):
        with self.assertRaises(TimeoutError):
            fricas_session.default_session().evaluate(["integrate(x*(1-x)^2014/(x+1),x)"], 1)
        self.assertEqual(fricas_engine.fricas_definite("x", "0", "1"), "1/2")


if __name__ == "__main__":
    unittest.main()
