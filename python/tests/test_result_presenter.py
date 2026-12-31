import unittest

from formatting import EXPLAINED_FUNCTIONS, EXPLAINED_NUMBERS, tidy_result, without_polar
from i18n import ui_text
from result_presenter import (
    build_result_summary,
    build_symbolic_steps,
    supports_symbolic_steps,
)

from solving import Ei, I, exp_polar, log, pi, sstr
from solving.parsing.solving_parser import parse_expr


class ResultPresenterTests(unittest.TestCase):
    def test_definite_summary_separates_exact_numeric_and_time(self):
        summary = build_result_summary(
            {
                "type": "definite",
                "raw": "1/3",
                "raw_type": "exact",
                "numeric_value": 1 / 3,
                "elapsed": 0.125,
            }
        )
        self.assertEqual(summary["exact"]["latex"], r"\frac{1}{3}")
        self.assertIn("0.333333", summary["result"]["latex"])
        self.assertEqual(summary["elapsed"], 0.125)
        self.assertEqual(summary["steps_state"], "loading")

    def test_divergent_definite_integral_is_reported_as_divergent(self):
        for raw in ("oo", "nan"):
            with self.subTest(raw=raw):
                record = {
                    "type": "definite",
                    "raw": raw,
                    "raw_type": "divergent",
                    "numeric_value": None,
                }
                summary = build_result_summary(record)
                self.assertEqual(summary["exact"], {"text_key": "not_available"})
                self.assertEqual(summary["result"], {"text_key": "divergent"})
                self.assertFalse(supports_symbolic_steps(record))

    def test_improper_limit_follows_the_side_and_sign_of_infinity(self):
        def limit_step(lower, upper):
            steps = build_symbolic_steps(
                {
                    "type": "improper",
                    "raw": "1",
                    "raw_type": "exact",
                    "func": "1/x^2",
                    "resolved_func": "1/x**2",
                    "lower": lower,
                    "upper": upper,
                }
            )
            return steps[1]["latex"]

        self.assertIn(r"\lim_{b\to\infty}\int_{1}^b", limit_step("1", "inf"))
        self.assertIn(r"\lim_{a\to-\infty}\int_a^{-1}", limit_step("-inf", "-1"))
        self.assertIn(r"\lim_{a\to-\infty}\int_a^0", limit_step("-inf", "inf"))
        # Reversed limits used to be written as b -> +infinity from the wrong end.
        self.assertIn(r"\lim_{b\to-\infty}\int_{-1}^b", limit_step("-1", "-inf"))
        self.assertIn(r"\lim_{a\to\infty}\int_a^{1}", limit_step("inf", "1"))

    def test_numerical_summary_has_no_symbolic_steps(self):
        record = {
            "type": "numerical",
            "raw": 2.5,
            "elapsed": 0.02,
        }
        summary = build_result_summary(record)
        self.assertEqual(summary["exact"]["text_key"], "not_available")
        self.assertIn("2.5", summary["result"]["latex"])
        self.assertEqual(summary["steps_state"], "hidden")
        self.assertFalse(supports_symbolic_steps(record))

    def test_definite_symbolic_steps_are_renderable_formulas(self):
        steps = build_symbolic_steps(
            {
                "type": "definite",
                "raw": "1/3",
                "raw_type": "exact",
                "func": "x^2",
                "resolved_func": "x^2",
                "lower": "0",
                "upper": "1",
            }
        )
        self.assertEqual(
            [step["key"] for step in steps],
            [
                "step_setup",
                "step_power_rule",
                "step_antiderivative",
                "step_bounds",
                "step_substitute",
                "step_simplify",
            ],
        )
        self.assertIn(r"\frac{x^{3}}{3}", steps[1]["latex"])
        self.assertEqual(steps[-1]["latex"], r"= \frac{1}{3}")

    def test_coursework_derivations_show_rules_in_both_views(self):
        from step_explainer import build_steps_for_record

        cases = [
            ("x*exp(x)", "(x-1)*exp(x)", "step_parts_formula", "Apply integration by parts"),
            ("2*x*cos(x^2)", "sin(x^2)", "step_substitution", "Change variables"),
            (
                "1/(x^2-1)",
                "log(x-1)/2-log(x+1)/2",
                "step_partial_fractions",
                "Decompose into partial fractions",
            ),
        ]
        for expr, answer, key, title in cases:
            with self.subTest(expr=expr):
                record = {"type": "indefinite", "raw_type": "exact", "func": expr, "raw": answer}
                steps = build_symbolic_steps(record)
                self.assertIn(key, [step["key"] for step in steps])
                self.assertIn(title, build_steps_for_record(record))
                self.assertTrue(steps[-1]["latex"].endswith("+ C"))

    def test_cyclic_parts_reaches_the_original_integral_and_solves_for_it(self):
        import calculation

        for f, lower, upper in [
            ("exp(x)*sin(x)", "", ""),
            ("exp(2*x)*cos(3*x)", "0", "1"),
            ("exp(-x)*sin(2*x)", "1", "-1"),
        ]:
            with self.subTest(function=f, bounds=(lower, upper)):
                context = calculation.read_context(f, "", lower, upper)
                out = calculation.auto_result("exact", context, timeout=None)
                record = calculation.build_record("exact", out, context)
                keys = [step["key"] for step in build_symbolic_steps(record)]
                self.assertEqual(keys.count("step_parts_formula"), 2)
                self.assertLess(
                    keys.index("step_cycle_returns"), keys.index("step_isolate_integral")
                )
                if lower:
                    self.assertIn("step_bounds", keys)
                else:
                    self.assertNotIn("step_verify", keys)

    def test_rules_for_radicals_trig_and_piecewise_integrands(self):
        cases = [
            ("sqrt(4-x^2)", "x*sqrt(4-x^2)/2+2*asin(x/2)", "step_trig_substitution"),
            ("sqrt(4+x^2)", "x*sqrt(4+x^2)/2+2*asinh(x/2)", "step_reduce_radical"),
            ("(1+x^2)^(-3/2)", "x/sqrt(x^2+1)", "step_trig_substitution"),
            ("1/sqrt(x^2-4)", "log(x+sqrt(x^2-4))", "step_equivalent_primitive"),
        ]
        for expr, answer, key in cases:
            with self.subTest(function=expr):
                record = {"type": "indefinite", "raw_type": "exact", "raw": answer, "func": expr}
                self.assertIn(key, [step["key"] for step in build_symbolic_steps(record)])
        record = {
            "type": "definite",
            "raw_type": "exact",
            "raw": "4",
            "numeric_value": 4,
            "func": "abs(x-1)",
            "lower": "-1",
            "upper": "3",
        }
        steps = build_symbolic_steps(record)
        self.assertEqual([s["key"] for s in steps].count("step_piecewise"), 2)
        self.assertIn("step_piecewise_join", [s["key"] for s in steps])

    def test_improper_derivation_evaluates_limits_but_does_not_cross_poles(self):
        for f, lo, hi, answer, complete in [
            ("exp(-x)", "0", "inf", "1", True),
            ("exp(-x^2)", "-inf", "inf", "sqrt(pi)", True),
            ("1/x^2", "-inf", "inf", "0", False),
        ]:
            with self.subTest(function=f):
                record = {
                    "type": "improper",
                    "raw_type": "exact",
                    "raw": answer,
                    "func": f,
                    "lower": lo,
                    "upper": hi,
                }
                self.assertEqual(
                    any(s["key"] == "step_evaluate_limits" for s in build_symbolic_steps(record)),
                    complete,
                )

    def test_derived_indefinite_steps_end_at_the_answer(self):
        record = {
            "type": "indefinite",
            "raw": "-cos(x)",
            "raw_type": "exact",
            "func": "sin(x)",
            "resolved_func": "sin(x)",
        }
        for _ in range(2):  # Showing the steps again must not add a second "+ C".
            steps = build_symbolic_steps(record)
            keys = [step["key"] for step in steps]
            self.assertNotIn("step_verify", keys)
            self.assertNotIn("step_antiderivative", keys)
            self.assertTrue(steps[-1]["latex"].endswith(r"\cos{\left(x \right)} + C"))
            self.assertEqual(steps[-1]["latex"].count("+ C"), 1)

    def test_cached_derivation_is_not_changed_by_showing_steps(self):
        lesson = [
            {
                "key": "step_standard_integral",
                "latex": r"\int \sin{\left(x \right)}\, dx=- \cos{\left(x \right)}",
            }
        ]
        record = {
            "type": "indefinite",
            "raw": "-cos(x)",
            "raw_type": "exact",
            "func": "sin(x)",
            "resolved_func": "sin(x)",
            "teaching_steps": lesson,
        }
        build_symbolic_steps(record)
        build_symbolic_steps(record)
        self.assertNotIn("+ C", lesson[0]["latex"])

    def test_steps_with_an_equivalence_line_still_state_the_answer(self):
        record = {
            "type": "indefinite",
            "raw_type": "exact",
            "raw": "log(x+sqrt(x^2-4))",
            "func": "1/sqrt(x^2-4)",
        }
        keys = [step["key"] for step in build_symbolic_steps(record)]
        self.assertIn("step_equivalent_primitive", keys)
        self.assertEqual(keys[-1], "step_antiderivative")
        self.assertNotIn("step_verify", keys)

    def test_underived_indefinite_steps_state_the_answer_without_a_check(self):
        from unittest import mock

        record = {
            "type": "indefinite",
            "raw": "-cos(x)",
            "raw_type": "exact",
            "func": "sin(x)",
            "resolved_func": "sin(x)",
        }
        with mock.patch("teaching_steps.derive_antiderivative", return_value=None):
            steps = build_symbolic_steps(record)
        self.assertEqual([s["key"] for s in steps], ["step_setup", "step_antiderivative"])
        self.assertTrue(steps[-1]["latex"].endswith("+ C"))

    def test_plain_text_indefinite_steps_have_no_derivative_check(self):
        from step_explainer import build_steps_for_record

        text = build_steps_for_record(
            {"type": "indefinite", "raw": "-cos(x)", "raw_type": "exact", "func": "sin(x)"}
        )
        self.assertIn("Antiderivative: F(x)", text)
        self.assertNotIn("Differentiate to verify", text)
        self.assertNotIn("Verification:", text)

    def test_no_closed_form_does_not_request_steps(self):
        record = {
            "type": "symbolic",
            "raw": "No closed-form",
            "display": "no closed-form",
        }
        self.assertFalse(supports_symbolic_steps(record))
        self.assertEqual(build_symbolic_steps(record), [])

    def test_special_function_results_render_as_formulas(self):
        summary = build_result_summary(
            {
                "type": "indefinite",
                "raw": "sqrt(2)*sqrt(pi)*fresnels(sqrt(2)*x/sqrt(pi))/2",
                "raw_type": "exact",
            }
        )
        self.assertIn(r"\frac{\sqrt{2} \sqrt{\pi} S\left(", summary["exact"]["latex"])
        self.assertTrue(summary["exact"]["latex"].endswith("+ C"))

    def test_complicated_definite_value_is_shown_as_a_number(self):
        summary = build_result_summary(
            {
                "type": "definite",
                "raw": "hyper((1/3, 1/2), (4/3,), -1)",
                "raw_type": "exact",
                "numeric_value": 0.9,
            }
        )
        self.assertEqual(summary["exact"], {"text_key": "exact_too_complex"})
        self.assertIn("0.9", summary["result"]["latex"])

    def test_named_functions_are_shown_and_explained(self):
        words = ui_text("English")
        for raw, value, latex, names in (
            ("Si(pi)", 1.85193705198, r"\operatorname{Si}{\left(\pi \right)}", ["Si"]),
            ("sqrt(pi)*erf(1)/2", 0.746824132812, r"\frac{\sqrt{\pi} \operatorname{erf}", ["erf"]),
            ("-Ei(1) + Ei(2)", 3.05911653964, r"\operatorname{Ei}", ["Ei"]),
            ("Ci(1)*Si(1)", 0.319, r"\operatorname{Ci}", ["Si", "Ci"]),
            ("sqrt(2)*sqrt(pi)*fresnels(sqrt(2)/sqrt(pi))/2", 0.310268301723, "S", ["fresnels"]),
        ):
            with self.subTest(raw=raw):
                exact = build_result_summary(
                    {"type": "definite", "raw": raw, "raw_type": "exact", "numeric_value": value}
                )["exact"]
                self.assertIn(latex, exact["latex"])
                self.assertEqual(exact["explained"], [f"function_{name}" for name in names])
                for key in exact["explained"]:
                    self.assertIsInstance(words[key], str)

    def test_every_function_on_the_list_has_an_explanation(self):
        words = ui_text("English")
        for name in (*EXPLAINED_FUNCTIONS, *map(sstr, EXPLAINED_NUMBERS)):
            self.assertIn(f"function_{name}", words)

    def test_an_antiderivative_explains_its_functions(self):
        exact = build_result_summary({"type": "indefinite", "raw": "Si(x)", "raw_type": "exact"})[
            "exact"
        ]
        self.assertTrue(exact["latex"].endswith("+ C"))
        self.assertEqual(exact["explained"], ["function_Si"])

    def test_tidying_keeps_the_value(self):
        # simplify turned the first one into a form that differs by 2*pi*i.
        half_turn = exp_polar(I * pi)
        for form, plain in (
            (log(-half_turn) - Ei(half_turn) + I * pi, -Ei(-1)),
            (
                -log(2) / 2 + log(-2 * half_turn) / 2 - Ei(2 * half_turn) / 2 + I * pi / 2,
                -Ei(-2) / 2,
            ),
        ):
            with self.subTest(form=form):
                self.assertEqual(tidy_result(form), plain)
                self.assertFalse(without_polar(form).has(exp_polar))

    def test_a_real_value_is_written_without_i(self):
        form = parse_expr("((-1 - 2*I)*exp(I) + (-1 + 2*I)*exp(-I))*exp(-2)/10")
        tidy = tidy_result(form)
        self.assertFalse(tidy.has(I))
        self.assertAlmostEqual(float(tidy.evalf()), complex(form.evalf()).real, 14)

    def test_named_functions_of_i_stay_numbers(self):
        summary = build_result_summary(
            {
                "type": "definite",
                "raw": "2*I*(polylog(3, -I) - polylog(3, I))",
                "raw_type": "exact",
                "numeric_value": 3.87578458503748,
            }
        )
        self.assertEqual(summary["exact"], {"text_key": "exact_too_complex"})

    def test_simple_definite_value_keeps_its_exact_form(self):
        summary = build_result_summary(
            {
                "type": "definite",
                "raw": "pi/4",
                "raw_type": "exact",
                "numeric_value": 0.785398,
            }
        )
        self.assertEqual(summary["exact"]["latex"], r"\frac{\pi}{4}")


if __name__ == "__main__":
    unittest.main()
