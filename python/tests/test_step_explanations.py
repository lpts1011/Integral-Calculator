import math
import unittest

from result_presenter import build_symbolic_steps
from step_explainer import (
    DISCONTINUOUS_MESSAGE,
    DIVERGENT_MESSAGE,
    STEPS_UNAVAILABLE_MESSAGE,
    build_steps_for_record,
    convergence_report,
)


class StepExplanationTests(unittest.TestCase):
    def test_steps_say_when_a_definite_integral_diverges(self):
        steps = build_steps_for_record(
            {
                "type": "definite",
                "func": "1/x",
                "resolved_func": "1/x",
                "shown_func": "1/x",
                "lower": "0",
                "upper": "1",
                "raw": "oo",
                "raw_type": "divergent",
            }
        )
        self.assertTrue(steps.endswith(DIVERGENT_MESSAGE))
        self.assertIn("lim x→0+ F(x) = −∞", steps)

    def test_an_antiderivative_that_jumps_is_used_in_pieces(self):
        # The antiderivative of atan(tan x) jumps at x = pi/2, so F(4) - F(0) is
        # 8 - 4*pi while the integral the calculator found is about 0.368.
        record = {
            "type": "definite",
            "func": "atan(tan(x))",
            "resolved_func": "atan(tan(x))",
            "lower": "0",
            "upper": "4",
            "raw": "0.3684315862",
            "raw_type": "exact",
            "numeric_value": 0.3684315862,
        }
        self.assertIn("step_split_jump", [step["key"] for step in build_symbolic_steps(record)])
        # A value that the pieces do not give is never explained by them.
        wrong = record | {"raw": "0.5", "numeric_value": 0.5}
        self.assertEqual(build_steps_for_record(wrong), DISCONTINUOUS_MESSAGE)
        self.assertEqual(build_symbolic_steps(wrong), [])
        # An antiderivative SymPy corrects with floor terms still gets steps.
        corrected = build_steps_for_record(
            {
                "type": "definite",
                "func": "1/(2+cos(x))",
                "resolved_func": "1/(cos(x) + 2)",
                "lower": "0",
                "upper": "2*pi",
                "raw": "2*sqrt(3)*pi/3",
                "raw_type": "exact",
                "numeric_value": 2 * math.pi / math.sqrt(3),
            }
        )
        self.assertIn("6. Difference", corrected)

    def test_convergence_report_handles_improper_integral(self):
        report = convergence_report("exp(-x)", "0", "inf", timeout=0)

        self.assertEqual(report["status"], "convergent")
        self.assertIn("Exact value", report["summary"])

    def test_steps_for_definite_record_are_click_generated(self):
        steps = build_steps_for_record(
            {
                "type": "definite",
                "func": "x^2",
                "resolved_func": "x**2",
                "shown_func": "x^2",
                "lower": "0",
                "upper": "1",
                "raw": "1/3",
            }
        )

        self.assertIn("Definite Integral Steps", steps)
        self.assertIn("Antiderivative", steps)

    def test_steps_show_na_for_unevaluated_symbolic_results(self):
        steps = build_steps_for_record(
            {
                "type": "definite",
                "func": "sin(x^2)*exp(x)",
                "resolved_func": "exp(x)*sin(x**2)",
                "shown_func": "sin(x^2)*e^x",
                "lower": "-0.35",
                "upper": "2*pi",
                "raw": "Integral(exp(x)*sin(x**2), (x, -0.35, 2*pi))",
                "raw_type": "unevaluated",
            }
        )

        self.assertEqual(steps, STEPS_UNAVAILABLE_MESSAGE)

    def test_steps_show_na_for_no_closed_form_records(self):
        steps = build_steps_for_record(
            {
                "type": "indefinite",
                "func": "exp(x)*sin(x^2)",
                "resolved_func": "exp(x)*sin(x**2)",
                "shown_func": "exp(x)*sin(x^2)",
                "raw": "Integral(exp(x)*sin(x**2), x)",
                "raw_type": "unevaluated",
            }
        )

        self.assertEqual(steps, STEPS_UNAVAILABLE_MESSAGE)


if __name__ == "__main__":
    unittest.main()
