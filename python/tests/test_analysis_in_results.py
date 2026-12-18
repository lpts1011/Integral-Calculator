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
        note = build_result_summary(record)["exact"]["note_key"]
        self.assertEqual(note, "analysis_divergent_note")


if __name__ == "__main__":
    unittest.main()
