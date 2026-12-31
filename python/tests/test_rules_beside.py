"""The calculator's own rules run in a second process while SymPy is still busy."""

import os
import threading
import time
import unittest
from unittest.mock import patch

import calculation
import integral_dispatcher
from integral_dispatcher import RULES, Stage, _RulesBeside
from integration_engine import CalculationCancelled
from symbolic_service import BESIDE, MAIN, warm_up

ANSWER = {"form": "1005", "number": 1005.0, "rule": "_reflection"}
PLAN = [Stage("sympy"), Stage(RULES)]


def context(function="sqrt(x)/(sqrt(2012-x)+sqrt(x))", lower="1", upper="2011"):
    return calculation.read_context(function, "", lower, upper)


def slow(answer, seconds):
    def ask(_context, *, timeout, cancel=None, beside=False):
        started = time.monotonic()
        while time.monotonic() - started < seconds:
            if cancel is not None and cancel.is_set():
                raise CalculationCancelled
            time.sleep(0.01)
        return answer

    return ask


class RulesBesideTests(unittest.TestCase):
    def test_two_processes(self):
        warm_up()
        self.assertNotEqual(MAIN.run(os.getpid, ()), BESIDE.run(os.getpid, ()))

    def test_a_quick_integral_never_starts_them(self):
        with patch("rule_answers.ask") as ask:
            rules = _RulesBeside(PLAN, context(), 8, None)
            rules.close()
            time.sleep(integral_dispatcher.RULES_START + 0.2)
        ask.assert_not_called()

    def test_the_answer_is_waited_for_and_made_once(self):
        with patch("rule_answers.ask", side_effect=slow(ANSWER, 0.3)) as ask:
            rules = _RulesBeside(PLAN, context(), 8, None)
            # A busy computer can start the timer's thread late.
            end = time.monotonic() + 10
            while not ask.called and time.monotonic() < end:
                time.sleep(0.01)
            self.assertEqual(rules.get(), ANSWER)
            self.assertTrue(rules.answered.is_set())
        ask.assert_called_once()
        self.assertTrue(ask.call_args.kwargs["beside"])

    def test_asked_early_they_run_at_once(self):
        with patch("rule_answers.ask", return_value=ANSWER) as ask:
            rules = _RulesBeside(PLAN, context(), 8, None)
            self.assertEqual(rules.get(), ANSWER)
            time.sleep(integral_dispatcher.RULES_START + 0.1)
        ask.assert_called_once()

    def test_cancel_reaches_a_running_search(self):
        cancel = threading.Event()
        with patch("rule_answers.ask", side_effect=slow(ANSWER, 5)):
            rules = _RulesBeside(PLAN, context(), 8, cancel)
            time.sleep(integral_dispatcher.RULES_START + 0.1)
            threading.Timer(0.1, cancel.set).start()
            started = time.monotonic()
            with self.assertRaises(CalculationCancelled):
                rules.get()
        self.assertLess(time.monotonic() - started, 1)

    def test_giac_stops_when_the_rules_have_an_answer(self):
        warm_up()

        def giac(_context, cancel):
            started = time.monotonic()
            while time.monotonic() - started < 6:
                if cancel.is_set():
                    raise CalculationCancelled
                time.sleep(0.01)

        started = time.monotonic()
        with (
            patch("giac_engine.giac_integrate", side_effect=giac),
            patch("integral_dispatcher._available", return_value=True),
        ):
            result = calculation.auto_result("exact", context(), timeout=8)
        self.assertEqual(result["raw_result"], "1005")
        self.assertLess(time.monotonic() - started, 5)


if __name__ == "__main__":
    unittest.main()
