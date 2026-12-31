"""The analysis runs before the engines, decides poles and odd symmetry, and stays on the record."""

import unittest
from unittest.mock import patch

import calculation
import engine_choice


def context(func, lower="", upper=""):
    return calculation.read_context(func, "", lower, upper)


def auto(func, lower="", upper=""):
    ctx = context(func, lower, upper)
    path = calculation.choose_path(calculation.AUTO_METHOD, ctx)
    result = calculation.auto_result(path, ctx, timeout=8)
    return result, calculation.build_record(path, result, ctx)


class AutoTests(unittest.TestCase):
    def test_a_pole_of_a_non_rational_integrand_is_divergent(self):
        result, record = auto("tan(x)", "0", "3")
        self.assertEqual(result["raw_type"], "divergent")
        self.assertEqual(record["analysis"]["convergence"], "divergent")

    def test_an_odd_integrand_on_a_symmetric_interval_is_zero(self):
        with patch.object(calculation, "exact_attempt") as attempt:
            result, record = auto("x^5*cos(x)^3*exp(x^2)", "-2", "2")
        attempt.assert_not_called()
        self.assertEqual(record["raw"], "0")
        self.assertEqual(record["raw_type"], "exact")
        self.assertEqual(record["numeric_value"], 0.0)
        self.assertTrue(record["by_symmetry"])

    def test_an_ordinary_result_keeps_its_analysis(self):
        _result, record = auto("x^2", "0", "1")
        self.assertEqual(record["raw"], "1/3")
        self.assertEqual(record["analysis"]["convergence"], "convergent")

    def test_an_antiderivative_records_its_domain(self):
        _result, record = auto("1/x")
        self.assertEqual(record["analysis"]["domain"], "(-∞, 0) ∪ (0, ∞)")

    def test_no_analysis_still_calculates(self):
        with patch("integral_analysis.analyze", return_value=None):
            _result, record = auto("1/x^2", "-1", "1")
        # The rational-pole test still decides this one.
        self.assertEqual(record["raw_type"], "divergent")
        self.assertNotIn("analysis", record)


class ComplexModeTests(unittest.TestCase):
    def test_every_engine_reports_the_pole_found_by_the_analysis(self):
        ctx = context("1/x^2", "-1", "1")
        for engine in ("sympy", "rubi"):
            with self.subTest(engine=engine):
                result = engine_choice.engine_result(engine, "exact", ctx, timeout=8)
                self.assertEqual(result["raw_type"], "divergent")
                self.assertEqual(result["decided_by"], "analysis")
                self.assertEqual(result["analysis"]["convergence"], "divergent")

    def test_a_pole_found_by_the_analysis_keeps_rubi_from_answering(self):
        with patch.object(engine_choice, "_rubi_form") as rubi:
            result = engine_choice.engine_result(
                "rubi", "exact", context("tan(x)", "0", "3"), timeout=8
            )
        rubi.assert_not_called()
        self.assertEqual(result["raw_type"], "divergent")


class PresentationTests(unittest.TestCase):
    def test_the_summary_carries_the_analysis_lines(self):
        from result_presenter import build_result_summary

        _result, record = auto("1/x^2", "-1", "1")
        lines = build_result_summary(record)["analysis"]
        self.assertEqual(lines[0]["class"], "warning")
        self.assertIn("x = 0", lines[0]["text"])

    def test_a_zero_by_symmetry_is_labelled(self):
        from result_presenter import build_result_summary

        _result, record = auto("x^3", "-2", "2")
        self.assertEqual(build_result_summary(record)["exact"]["note_key"], "symmetry_note")

    def test_a_pole_found_by_the_analysis_is_not_credited_to_the_engine(self):
        from result_presenter import build_result_summary

        ctx = context("1/x^2", "-1", "1")
        result = engine_choice.engine_result("rubi", "exact", ctx, timeout=8)
        record = calculation.build_record("exact", result, ctx)
        note = build_result_summary(record)["result"]["note_key"]
        self.assertEqual(note, "analysis_divergent_note")


PV_RECORD = {
    "type": "definite",
    "raw": "",
    "raw_type": "divergent",
    "display": "Divergent",
    "numeric_value": None,
    "func": "1/x",
    "resolved_func": "1/x",
    "lower": "-1",
    "upper": "1",
    "analysis": {"kind": "definite", "points": [{"text": "0", "x": 0.0, "kind": "pole"}]},
}


class PrincipalValuePresentationTests(unittest.TestCase):
    def test_summary_shows_principal_value(self):
        from result_presenter import build_result_summary

        record = {**PV_RECORD, "principal_value": {"raw": "0", "value": 0.0, "source": "exact"}}
        pv = build_result_summary(record)["principal_value"]
        self.assertEqual(pv["latex"], "0")
        self.assertEqual(pv["note_key"], "principal_value_note")
        numerical = {"raw": None, "value": 0.0450612381233, "source": "numerical"}
        pv = build_result_summary({**PV_RECORD, "principal_value": numerical})["principal_value"]
        self.assertEqual(pv["latex"], r"\approx 0.04506123812")

    def test_summary_without_principal_value_has_no_key(self):
        from result_presenter import build_result_summary

        self.assertNotIn("principal_value", build_result_summary(PV_RECORD))

    def test_pv_steps(self):
        from result_presenter import build_methods, build_symbolic_steps, supports_symbolic_steps

        record = {**PV_RECORD, "principal_value": {"raw": "0", "value": 0.0, "source": "exact"}}
        self.assertTrue(supports_symbolic_steps(record))
        # First why the integral diverges, then its principal value.
        self.assertEqual(build_symbolic_steps(record)[-1]["key"], "step_diverges")
        reason, principal = build_methods(record)
        self.assertEqual(
            [m["label"] for m in (reason, principal)], ["Why it diverges", "Principal value"]
        )
        steps = principal["steps"]
        self.assertEqual(
            [step["key"] for step in steps], ["step_setup", "step_pv_definition", "step_pv_result"]
        )
        self.assertIn(r"\lim_{\varepsilon \to 0^{+}}", steps[1]["latex"])
        self.assertTrue(steps[2]["latex"].endswith("=0"))
        self.assertEqual([m["label"] for m in build_methods(PV_RECORD)], ["Why it diverges"])


if __name__ == "__main__":
    unittest.main()
