import math
import unittest

from i18n import ui_text
from math_extensions import (
    compute_arc_length,
    compute_area_between,
    compute_area_breakdown,
    compute_polar_area,
    compute_revolution_volume,
    convergence_report,
    integration_by_parts_helper,
    substitution_integral_helper,
    verify_antiderivative,
)
from result_presenter import build_symbolic_steps
from step_explainer import (
    DISCONTINUOUS_MESSAGE,
    DIVERGENT_MESSAGE,
    STEPS_UNAVAILABLE_MESSAGE,
    build_steps_for_record,
)


class InteractiveMathToolsTests(unittest.TestCase):
    def test_reversed_limits_preserve_geometric_measures(self):
        for function in ("x", "x+2", "x-2"):
            with self.subTest(function=function):
                forward = compute_area_breakdown(function, "-1", "1")
                reverse = compute_area_breakdown(function, "1", "-1")
                self.assertAlmostEqual(reverse["signed"], -forward["signed"])
                for key in ("absolute", "positive_area", "negative_area", "negative_signed"):
                    self.assertAlmostEqual(reverse[key], forward[key])
        # A zero signed integral must not come back as -0.0 and show "-0".
        self.assertEqual(math.copysign(1, compute_area_breakdown("x", "1", "-1")["signed"]), 1)
        self.assertAlmostEqual(compute_arc_length("x", "1", "0")["numeric"], math.sqrt(2))
        self.assertAlmostEqual(compute_polar_area("1", "2*pi", "0")["numeric"], math.pi)
        self.assertAlmostEqual(compute_revolution_volume("x", "1", "0")["numeric"], math.pi / 3)
        self.assertAlmostEqual(
            compute_revolution_volume("x", "1", "0", "y")["numeric"], 2 * math.pi / 3
        )

    def test_y_axis_shells_are_never_negative(self):
        # The region between y = f(x) and the x-axis; shells below the axis
        # used to subtract volume (rotating y = -x on [0, 1] gave -2π/3).
        cases = (
            ("-x", "0", "1", "2*π/3", 2 * math.pi / 3),
            ("x", "-1", "0", "2*π/3", 2 * math.pi / 3),
            ("x-1", "0", "2", "2*π", 2 * math.pi),
            ("sin(x)", "0", "2*pi", "8*π^2", 8 * math.pi**2),
        )
        for function, lower, upper, exact, value in cases:
            with self.subTest(function=function, lower=lower, upper=upper):
                volume = compute_revolution_volume(function, lower, upper, "y")
                self.assertEqual(volume["exact"], exact)
                self.assertAlmostEqual(volume["numeric"], value, places=9)
                self.assertIsNone(volume["note"])

    def test_y_axis_shells_from_both_sides_are_counted_once(self):
        # Both sides of the y-axis sweep the same shells; the old formula
        # cancelled them (x^2 on [-1, 1] gave 0) or added them twice.
        cases = (
            ("x^2", "-1", "1", "π/2", math.pi / 2),
            ("x^2", "-1", "2", "8*π", 8 * math.pi),
            ("x^3", "-1", "1", "4*π/5", 4 * math.pi / 5),
            ("x-1", "-1", "2", "10*π/3", 10 * math.pi / 3),
            ("sin(x)", "-pi", "pi", "4*π^2", 4 * math.pi**2),
        )
        for function, lower, upper, exact, value in cases:
            with self.subTest(function=function, lower=lower, upper=upper):
                volume = compute_revolution_volume(function, lower, upper, "y")
                self.assertEqual(volume["exact"], exact)
                self.assertAlmostEqual(volume["numeric"], value, places=9)
                self.assertIn("both sides", volume["note"])

    def test_y_axis_volume_without_closed_form_uses_checked_engine(self):
        # 2π∫₀³ x|cos(x) - x/2| dx; |·| has a kink at a transcendental root.
        volume = compute_revolution_volume("cos(x)-x/2", "0", "3", "y")
        self.assertIsNone(volume["exact"])
        self.assertAlmostEqual(volume["numeric"], 40.8285388152, places=6)

    def test_area_resolves_narrow_peaks(self):
        area = compute_area_breakdown("exp(-1000000*(x-0.12345)^2)", "0", "1")
        expected = math.sqrt(math.pi) / 1000
        self.assertAlmostEqual(area["signed"], expected, places=11)
        self.assertAlmostEqual(area["absolute"], expected, places=11)

    def test_area_handles_integrable_endpoints_and_rejects_poles(self):
        self.assertAlmostEqual(compute_area_breakdown("1/sqrt(x)", "0", "1")["absolute"], 2.0)
        with self.assertRaises(ValueError):
            compute_area_breakdown("1/x", "-1", "1")

    def test_polar_area_template_computes_circle_area(self):
        result = compute_polar_area("2*cos(theta)", "-pi/2", "pi/2")

        self.assertEqual(result["exact"], "π")
        self.assertAlmostEqual(result["numeric"], 3.141592653589793, places=10)

    def test_antiderivative_verification(self):
        verification = verify_antiderivative("sin(x)", "-cos(x)")

        self.assertTrue(verification["ok"])
        self.assertEqual(verification["difference"], "0")

    def test_area_substitution_and_parts_helpers(self):
        area = compute_area_breakdown("x", "-1", "1")
        substitution = substitution_integral_helper("2*x*cos(x^2)", "u=x^2")
        by_parts = integration_by_parts_helper("x", "exp(x)")

        self.assertAlmostEqual(area["absolute"], 1.0, places=10)
        self.assertEqual(substitution["transformed_integrand"], "cos(u)")
        self.assertEqual(substitution["x_of_u"], "sqrt(u)")
        self.assertIn("(x - 1)*e^(x)", by_parts["result"])

    def test_arc_length_and_revolution_volume(self):
        arc = compute_arc_length("x", "0", "1")
        volume = compute_revolution_volume("x", "0", "1")

        self.assertEqual(arc["exact"], "sqrt(2)")
        self.assertEqual(volume["exact"], "π/3")
        self.assertEqual(volume["latex"]["exact"], r"\frac{\pi}{3}")

    def test_arc_length_without_closed_form_returns_only_a_number(self):
        arc = compute_arc_length("sin(x)", "0", "pi")

        self.assertIsNone(arc["exact"])
        self.assertIsNone(arc["latex"]["exact"])
        self.assertAlmostEqual(arc["numeric"], 3.8201977890, places=8)

    def test_wrong_closed_forms_are_replaced_by_checked_numbers(self):
        # The symbolic engine mishandles |sin| over several periods: the y-axis
        # volume of sin(x) on [0, 10] came out as -9.82 and this polar area as 6.80.
        volume = compute_revolution_volume("sin(x)", "0", "10", "y")
        self.assertIsNone(volume["exact"])
        self.assertAlmostEqual(volume["numeric"], 2 * math.pi * 29.8524176659, places=5)

        polar = compute_polar_area("abs(sin(2*theta))+1", "0", "7")
        self.assertIsNone(polar["exact"])
        self.assertAlmostEqual(polar["numeric"], 9.6646997794, places=7)

        # Correct closed forms are kept.
        self.assertEqual(compute_polar_area("1+abs(cos(theta))", "0", "2*pi")["exact"], "4 + 3*π/2")
        self.assertEqual(compute_revolution_volume("x-1", "0", "3", "y")["exact"], "29*π/3")

    def test_divergent_arc_length_is_reported(self):
        # The arc length of 1/x on [0, 1] is infinite; it was shown as 0.847.
        with self.assertRaisesRegex(ValueError, "diverges"):
            compute_arc_length("1/x", "0", "1")

    def test_arc_length_of_a_folded_curve(self):
        # |sin(x)| is as long as sin(x); its derivative used to stop the tool.
        folded = compute_arc_length("abs(sin(x))", "0", "10")
        plain = compute_arc_length("sin(x)", "0", "10")
        self.assertAlmostEqual(folded["numeric"], plain["numeric"], places=6)
        self.assertAlmostEqual(compute_arc_length("abs(x)", "-1", "2")["numeric"], 3 * math.sqrt(2))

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
        self.assertEqual(steps, DIVERGENT_MESSAGE)

    def test_area_shows_zero_where_the_parts_cancel(self):
        # sin(x) on [0, 2*pi] showed a signed integral of 2.22e-16.
        area = compute_area_breakdown("sin(x)", "0", "2*pi")
        self.assertEqual(area["signed"], 0.0)
        self.assertAlmostEqual(area["positive_area"], 2.0, places=10)
        self.assertAlmostEqual(area["negative_area"], 2.0, places=10)
        # Small but real values are kept.
        self.assertAlmostEqual(compute_area_breakdown("x", "0", "1e-5")["signed"], 5e-11, places=20)

    def test_steps_are_not_shown_for_an_antiderivative_that_jumps(self):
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
        self.assertEqual(build_steps_for_record(record), DISCONTINUOUS_MESSAGE)
        self.assertEqual(build_symbolic_steps(record), [])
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

    def test_steps_are_translated(self):
        table = ui_text("中文（简体）")["message_text"]
        steps = build_steps_for_record(
            {
                "type": "definite",
                "func": "x^2",
                "resolved_func": "x**2",
                "shown_func": "x^2",
                "lower": "0",
                "upper": "1",
                "raw": "1/3",
                "numeric_value": 1 / 3,
            },
            table,
        )
        self.assertIn("定积分步骤", steps)
        self.assertIn("1. 函数：f(x) = x^2", steps)
        self.assertIn("4. 代入上限：F(1) = 1/3", steps)
        self.assertNotIn("Antiderivative", steps)
        self.assertEqual(build_steps_for_record(None, table), "还没有计算结果。请先进行一次计算。")

    def test_area_between_curves_uses_meeting_points_without_limits(self):
        for f, g, meetings, exact, value in (
            ("x+2", "x^2", ["-1", "2"], "9/2", 4.5),
            ("x^2", "x+2", ["-1", "2"], "9/2", 4.5),
            ("x^3", "x", ["-1", "0", "1"], "1/2", 0.5),
            ("sqrt(x)", "x^2", ["0", "1"], "1/3", 1 / 3),
        ):
            with self.subTest(f=f, g=g):
                result = compute_area_between(f, g)
                self.assertTrue(result["limits_from_meetings"])
                self.assertEqual(result["meetings"], meetings)
                self.assertEqual(result["exact"], exact)
                self.assertAlmostEqual(result["numeric"], value, places=10)
        # x^3 - x changes sign at 0, so the top curve swaps there.
        self.assertEqual(
            [piece["text"] for piece in compute_area_between("x^3", "x")["pieces"]],
            ["∫[-1, 0] (x^3 - x) dx", "∫[0, 1] (x - x^3) dx"],
        )
        # The lower curve is bracketed only when it is a sum or negative.
        self.assertEqual(
            [piece["text"] for piece in compute_area_between("x+2", "x^2-1")["pieces"]],
            ["∫[1/2 - sqrt(13)/2, 1/2 + sqrt(13)/2] (x + 2 - (x^2 - 1)) dx"],
        )
        self.assertEqual(
            compute_area_between("x+2", "x^2")["pieces"][0]["latex"],
            r"\int_{-1}^{2}\left(x + 2 - x^{2}\right)dx",
        )

    def test_area_between_curves_splits_where_they_cross(self):
        result = compute_area_between("sin(x)", "cos(x)", "0", "2*pi")
        self.assertEqual(result["meetings"], ["π/4", "5*π/4"])
        self.assertEqual(result["exact"], "4*sqrt(2)")
        self.assertAlmostEqual(result["numeric"], 4 * math.sqrt(2), places=10)
        # A crossing with no exact form is found numerically.
        result = compute_area_between("sin(x)", "x/2", "0", "3")
        self.assertEqual(result["meetings"], ["1.895494267"])
        self.assertIsNone(result["exact"])
        self.assertAlmostEqual(result["numeric"], 1.1016032940, places=8)
        # The checked engine overrules a wrong closed form.
        self.assertIsNone(compute_area_between("abs(sin(x))", "0", "0", "10")["exact"])
        self.assertEqual(compute_area_between("exp(x)", "x", "1", "0")["exact"], "-3/2 + E")

    def test_area_between_curves_explains_what_it_cannot_do(self):
        for arguments, message in (
            (("x", "x^2", "0", ""), "Enter both limits"),
            (("sin(x)", "0"), "periodic functions"),
            (("x^2+1", "0"), "fewer than two points"),
            (("1/x", "x"), "singularity"),
        ):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(ValueError, message):
                compute_area_between(*arguments)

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
