"""Compare Engines: every engine on one integral, every answer checked by verification.verify."""

import unittest
from unittest.mock import patch

import calculation
import engine_choice
import verification


def context(func, lower="", upper=""):
    return calculation.read_context(func, "", lower, upper)


def compare(func, lower="", upper=""):
    ctx = context(func, lower, upper)
    path = calculation.choose_path(calculation.AUTO_METHOD, ctx)
    return engine_choice.compare_engines(path, ctx, timeout=6)


def by_engine(report):
    return {row["engine"]: row for row in report["rows"]}


NO_EXTERNAL = (
    patch("giac_engine.giac_available", return_value=False),
    patch("fricas_session.fricas_command", return_value=None),
)


class CompareEnginesTests(unittest.TestCase):
    def setUp(self):
        for patcher in NO_EXTERNAL:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_every_engine_has_a_row_in_order(self):
        report = compare("x^2", "0", "1")
        self.assertEqual(
            [row["engine"] for row in report["rows"]], list(engine_choice.SYMBOLIC_ENGINES)
        )
        rows = by_engine(report)
        self.assertEqual(rows["sympy"]["verdict"], "verified")
        self.assertEqual(rows["sympy"]["result"], "1/3")
        self.assertEqual(rows["fricas"]["verdict"], "unavailable")
        self.assertIsNone(rows["fricas"]["time"])

    def test_agreeing_engines_are_summarised(self):
        report = compare("x^2", "0", "1")
        self.assertEqual(report["summary"], "2 engines agree (SymPy, Rubi rules).")

    def test_shared_reference_and_incremental_rows(self):
        rows = []
        with patch("verification.reference_number", return_value=1 / 3) as reference:
            result = engine_choice.compare_engines(
                "exact", context("x^2", "0", "1"), on_row=rows.append
            )
        reference.assert_called_once()
        self.assertCountEqual(rows, result["rows"])

    def test_power_below_one_reaches_the_engines(self):
        rows = by_engine(compare("x^(-99/100)", "0", "1"))
        self.assertEqual(rows["sympy"]["verdict"], "verified")
        self.assertEqual(rows["sympy"]["result"], "100")

    def test_a_failed_check_shows_the_withheld_answer(self):
        with patch.object(engine_choice, "_rubi_form", return_value="0"):
            report = compare("1/(2+cos(x))", "0", "2*pi")
        row = by_engine(report)["rubi"]
        self.assertEqual(row["verdict"], "failed")
        self.assertEqual(row["result"], "0")

    def test_a_pole_makes_every_row_divergent(self):
        report = compare("1/x^2", "-1", "1")
        rows = by_engine(report)
        self.assertEqual(rows["sympy"]["verdict"], "divergent (analysis)")
        self.assertEqual(rows["rubi"]["verdict"], "divergent (analysis)")
        self.assertEqual(report["summary"], "The integral diverges.")

    def test_antiderivatives_may_differ_by_a_constant(self):
        report = compare("x*exp(x)")
        self.assertIn("differ by a constant", report["summary"])

    def test_the_analysis_runs_once(self):
        with patch("integral_analysis.analyze", return_value=None) as analyze:
            compare("x^2", "0", "1")
        analyze.assert_called_once()


class VerificationTests(unittest.TestCase):
    def test_one_check_for_every_path(self):
        ctx = context("x^2", "0", "1")
        good = {"kind": "definite", "raw_result": "1/3", "raw_type": "exact"}
        bad = {"kind": "definite", "raw_result": "1/2", "raw_type": "exact"}
        self.assertEqual(verification.verify("exact", ctx, good), "passed")
        self.assertEqual(verification.verify("exact", ctx, bad), "failed")

    def test_an_antiderivative_is_checked_by_its_derivative(self):
        ctx = context("cos(x)")
        self.assertEqual(
            verification.verify("exact", ctx, {"kind": "indefinite", "raw_result": "sin(x)"}),
            "passed",
        )
        self.assertEqual(
            verification.verify("exact", ctx, {"kind": "indefinite", "raw_result": "cos(x)"}),
            "failed",
        )

    def test_hypergeometric_branch_can_be_checked(self):
        candidate = {
            "kind": "indefinite",
            "raw_result": "x*hyper((1/4,1/2),(5/4,),x**4*exp_polar(I*pi))",
        }
        self.assertEqual(
            verification.verify("exact", context("1/sqrt(1+x^4)"), candidate), "passed"
        )
        self.assertEqual(
            verification.verify("exact", context("1/sqrt(1+x^2)"), candidate), "failed"
        )

    def test_auto_uses_the_same_number_check(self):
        with patch("verification.agrees_with_number", return_value=True) as agrees:
            calculation._matches_the_number("exact", {"numeric_value": 0.5}, "1/3")
        agrees.assert_called_once()
        self.assertTrue(calculation._matches_the_number("exact", {"numeric_value": 1 / 3}, "1/3"))
        self.assertFalse(calculation._matches_the_number("exact", {"numeric_value": 1 / 3}, "1/2"))


if __name__ == "__main__":
    unittest.main()
