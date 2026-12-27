"""The one scheduler: analysis, a plan by integrand and cost, shared verification, choice."""

import unittest
from unittest.mock import patch

import calculation
import integral_dispatcher as dispatcher
from integral_dispatcher import Stage
from symbolic_methods import SymbolicTimeoutError


def context(func, lower="", upper=""):
    return calculation.read_context(func, "", lower, upper)


def engines(plan):
    return [stage.engine for stage in plan]


def all_engines(available=True):
    return (
        patch("giac_engine.giac_available", return_value=available),
        patch(
            "fricas_session.fricas_command", return_value=(["fricas"], None) if available else None
        ),
    )


class FeatureTests(unittest.TestCase):
    def test_kinds_of_integrand(self):
        self.assertEqual(dispatcher.features(context("1/(x^2+1)")), {"rational"})
        self.assertIn("odd_root", dispatcher.features(context("x^(1/3)/(1+x)")))
        self.assertIn("radical", dispatcher.features(context("sqrt(1-x^2)")))
        self.assertIn("special", dispatcher.features(context("erf(x)")))
        self.assertEqual(dispatcher.features(context("x*exp(x)")), frozenset())


class PlanTests(unittest.TestCase):
    def setUp(self):
        for patcher in all_engines():
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_rational_antiderivative_asks_sympy_before_fricas(self):
        plan = dispatcher.auto_plan("exact", context("1/(x^3+1)"))
        self.assertEqual(engines(plan), ["teaching", "sympy", "rules", "fricas", "giac"])
        self.assertIsNone(plan[1].seconds)

    def test_other_antiderivatives_give_sympy_a_quick_try_then_fricas(self):
        plan = dispatcher.auto_plan("exact", context("x*exp(x)"))
        self.assertEqual(engines(plan), ["teaching", "sympy", "rules", "fricas", "sympy", "giac"])
        self.assertEqual(plan[1].seconds, calculation.QUICK_SYMPY_SECONDS)
        self.assertTrue(plan[4].after_timeout)

    def test_a_definite_integral(self):
        plan = dispatcher.auto_plan("exact", context("x^2", "0", "1"))
        self.assertEqual(engines(plan), ["sympy", "giac", "rules", "recognition", "sympy"])
        self.assertTrue(dispatcher.runs_beside("exact", context("x^2", "0", "1")))
        self.assertFalse(dispatcher.runs_beside("exact", context("x^2")))
        self.assertFalse(dispatcher.runs_beside("numerical", context("x^2", "0", "1")))

    def test_missing_engines_are_left_out(self):
        with (
            patch("giac_engine.giac_available", return_value=False),
            patch("fricas_session.fricas_command", return_value=None),
        ):
            plan = dispatcher.auto_plan("exact", context("x*exp(x)"))
            self.assertEqual(engines(plan), ["teaching", "sympy", "rules", "sympy"])
            self.assertFalse(dispatcher.runs_beside("exact", context("x^2", "0", "1")))


class RunTests(unittest.TestCase):
    def test_reciprocal_phase_both_directions(self):
        for wave, expected in (
            ("sin(1/x)/x", 0.624713256427714),
            ("sin(1/x)/x^(3/2)", 0.632777533868738),
        ):
            for a, b, sign in (("0", "1", 1), ("1", "0", -1)):
                result = dispatcher.run_auto("exact", context(wave, a, b), timeout=8)
                self.assertEqual(result["route"], ["rules:answer"])
                self.assertAlmostEqual(result["numeric_value"], sign * expected, places=10)

    def test_arctangent_square(self):
        from verification import verify

        ctx = context("atan(x)^2")
        result = dispatcher.run_auto("exact", ctx, timeout=8)
        self.assertEqual(result["raw_type"], "exact")
        self.assertEqual(verify("exact", ctx, result), "passed")

    def test_the_route_is_recorded(self):
        result = calculation.auto_result("exact", context("x^2", "0", "1"), timeout=8)
        self.assertEqual(result["route"], ["sympy:answer"])
        result = calculation.auto_result("exact", context("1/x^2", "-1", "1"), timeout=8)
        self.assertEqual(result["route"], ["analysis"])

    def test_an_answer_that_fails_the_shared_check_goes_to_the_next_stage(self):
        wrong = {
            "kind": "indefinite",
            "shown_func": "cos(x)",
            "display_str": "cos(x)",
            "raw_result": "cos(x)",
            "raw_type": "exact",
            "numeric_value": None,
            "closed_form": True,
        }
        with (
            patch("calculation._derive_lesson", return_value=None),
            patch("calculation.exact_attempt", return_value=wrong),
            patch("rule_answers.ask", return_value=None),
            patch("fricas_engine.fricas_integrate", return_value=None),
            patch("giac_engine.giac_available", return_value=True),
            patch("giac_engine.giac_integrate", return_value="sin(x)"),
        ):
            result = calculation.auto_result("exact", context("cos(x)"), timeout=8)
        self.assertEqual(result["raw_result"], "sin(x)")
        self.assertEqual(result["exact_source"], "giac")
        self.assertIn("sympy:none", result["route"])
        self.assertEqual(result["route"][-1], "giac:answer")

    def test_a_sympy_time_out_gives_sympy_the_rest_after_fricas(self):
        calls = []

        def attempt(_context, *, timeout, cancel=None):
            calls.append(timeout)
            if len(calls) == 1:
                from symbolic_methods import SymbolicTimeoutError

                raise SymbolicTimeoutError("slow")
            return {
                "kind": "indefinite",
                "raw_type": "exact",
                "raw_result": "x*exp(x) - exp(x)",
                "display_str": "",
                "numeric_value": None,
                "closed_form": True,
                "shown_func": "x*exp(x)",
            }

        with (
            patch("calculation._derive_lesson", return_value=None),
            patch("calculation.exact_attempt", side_effect=attempt),
            patch("rule_answers.ask", return_value=None),
            patch("fricas_engine.fricas_integrate", return_value=None),
        ):
            result = calculation.auto_result("exact", context("x*exp(x)"), timeout=8)
        self.assertEqual(calls[0], calculation.QUICK_SYMPY_SECONDS)
        self.assertLessEqual(calls[1], 8 - calculation.QUICK_SYMPY_SECONDS + 0.5)
        self.assertEqual(result["raw_result"], "x*exp(x) - exp(x)")

    def test_complex_mode_and_compare_use_the_same_single_stage(self):
        with patch.object(dispatcher, "run_single", wraps=dispatcher.run_single) as single:
            import engine_choice

            engine_choice.engine_result("sympy", "exact", context("x^2", "0", "1"), timeout=8)
            self.assertEqual(single.call_count, 1)
            engine_choice.compare_engines("exact", context("x^2", "0", "1"), timeout=8)
            self.assertEqual(single.call_count, 1 + len(engine_choice.SYMBOLIC_ENGINES))

    def test_stage_defaults(self):
        self.assertEqual(Stage("giac"), Stage("giac", None, False))


class PrincipalValueTests(unittest.TestCase):
    def test_auto_divergent_carries_principal_value(self):
        result = dispatcher.run_auto("exact", context("1/x", "-1", "1"), timeout=8)
        self.assertEqual(result["raw_type"], "divergent")
        self.assertEqual(result["principal_value"]["raw"], "0")

    def test_complex_mode_divergent_carries_principal_value(self):
        result = dispatcher.run_single("sympy", "exact", context("1/x", "-1", "2"), timeout=8)
        self.assertEqual(result["decided_by"], "analysis")
        self.assertEqual(result["principal_value"]["raw"], "log(2)")

    def test_improper_divergent_has_no_principal_value(self):
        result = dispatcher.run_auto("improper", context("1/x", "-1", "oo"), timeout=8)
        self.assertNotIn("principal_value", result)

    def test_no_principal_value_leaves_no_key(self):
        result = dispatcher.run_auto("exact", context("1/x^2", "-1", "1"), timeout=8)
        self.assertNotIn("principal_value", result)

    def test_record_keeps_principal_value(self):
        pv = {"raw": "0", "value": 0.0, "source": "exact"}
        ctx = context("1/x", "-1", "1")
        result = {**calculation.divergent_result("exact", ctx), "principal_value": pv}
        self.assertEqual(calculation.build_record("exact", result, ctx)["principal_value"], pv)

    def test_compare_does_not_repeat_the_principal_value(self):
        from unittest.mock import patch as mock_patch

        with mock_patch("principal_value.principal_value", return_value=None) as pv:
            dispatcher.run_compare("exact", context("1/x", "-1", "1"), timeout=8)
        self.assertLessEqual(pv.call_count, 1)


class DefinitePlanTests(unittest.TestCase):
    """A definite integral asks the fast engines before giving SymPy all its time."""

    def test_sympy_gets_a_short_turn_and_the_rest_at_the_end(self):
        with all_engines()[0], all_engines()[1]:
            plan = dispatcher.auto_plan("exact", context("x^2", "0", "1"))
        self.assertEqual(engines(plan), ["sympy", "giac", "rules", "recognition", "sympy"])
        self.assertEqual(plan[0].seconds, calculation.DEFINITE_SYMPY_SECONDS)
        self.assertTrue(plan[-1].after_timeout)

    def _run(self, attempts, giac=None, recognized=None):
        ctx = context("sin(x^2)*exp(-x)", "0", "1")
        number = calculation.number_result(ctx, "exact", 0.1509125672, 1e-12)
        with (
            all_engines()[0],
            all_engines()[1],
            patch("integral_analysis.analyze", return_value=None),
            patch("calculation.exact_attempt", side_effect=attempts) as attempt,
            patch("calculation.numerical_fallback_result", return_value=number) as fallback,
            patch("giac_engine.giac_integrate", return_value=giac),
            patch("value_recognition.recognize_value", return_value=recognized),
        ):
            result = dispatcher.run_auto("exact", ctx, timeout=8)
        return result, attempt, fallback

    def test_recognition_answers_without_waiting_for_the_rest(self):
        result, attempt, _ = self._run([SymbolicTimeoutError()], recognized="pi/20")
        self.assertEqual(result["recognized"], "pi/20")
        self.assertEqual(attempt.call_count, 1)

    def test_a_slow_exact_form_is_still_found(self):
        exact = {"kind": "definite", "raw_type": "exact", "raw_result": "1", "numeric_value": 1.0}
        result, attempt, _ = self._run([SymbolicTimeoutError(), exact])
        self.assertEqual(result["raw_result"], "1")
        self.assertEqual([c.kwargs["timeout"] for c in attempt.call_args_list], [2.0, 6.0])

    def test_the_number_is_calculated_once(self):
        result, _, fallback = self._run([SymbolicTimeoutError(), SymbolicTimeoutError()])
        self.assertAlmostEqual(result["numeric_value"], 0.1509125672)
        self.assertEqual(fallback.call_count, 1)


if __name__ == "__main__":
    unittest.main()
