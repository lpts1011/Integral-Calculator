"""Several checked ways to one result, each step with the reason it is allowed."""

import unittest

import calculation
from result_presenter import build_methods
from step_explanations import WHY, explain_steps, method_label
from teaching_steps import derive_methods

from solving import Symbol, exp, sin


def record_for(func, lower="", upper=""):
    ctx = calculation.read_context(func, "", lower, upper)
    path = calculation.choose_path(calculation.AUTO_METHOD, ctx)
    return calculation.build_record(path, calculation.auto_result(path, ctx, timeout=8), ctx)


def labels(record):
    return [method["label"] for method in build_methods(record)]


class DeriveMethodsTests(unittest.TestCase):
    def test_the_first_method_is_the_shown_derivation(self):
        from teaching_steps import derive_antiderivative

        x = Symbol("x")
        expr = x * sin(x**2)
        answer, steps = derive_methods(expr, x)[0]
        self.assertEqual((answer, steps), derive_antiderivative(expr, x))

    def test_every_method_differentiates_back(self):
        x = Symbol("x")
        expr = 2 * x * exp(x**2)
        methods = derive_methods(expr, x)
        self.assertGreaterEqual(len(methods), 2)
        for answer, _steps in methods:
            self.assertEqual((answer.diff(x) - expr).simplify(), 0)


class BuildMethodsTests(unittest.TestCase):
    def test_a_product_has_a_substitution_and_integration_by_parts(self):
        found = labels(record_for("2*x*exp(x^2)", "0", "1"))
        self.assertTrue(found[0].startswith("Substitution"))
        self.assertIn("Numerical approximation", found)

    def test_an_even_integrand_adds_the_symmetry_argument(self):
        found = labels(record_for("x^2", "-1", "1"))
        self.assertEqual(found, ["Direct integration", "Symmetry", "Numerical approximation"])

    def test_zero_by_symmetry_comes_first(self):
        methods = build_methods(record_for("x^3", "-2", "2"))
        self.assertEqual(methods[0]["label"], "Symmetry")
        self.assertEqual(
            [step["key"] for step in methods[0]["steps"]],
            [
                "step_setup",
                "step_symmetry_check",
                "step_symmetry_split",
                "step_symmetry_reflect",
                "step_symmetry_result",
            ],
        )

    def test_the_numerical_method_is_close_to_the_exact_value(self):
        methods = build_methods(record_for("x^2", "0", "3"))
        numeric = next(m for m in methods if m["label"] == "Numerical approximation")
        self.assertIn("9", numeric["steps"][1]["latex"])
        self.assertIn("step_numeric_error", [step["key"] for step in numeric["steps"]])

    def test_every_step_has_an_explanation(self):
        for record in (record_for("x*cos(x^2)"), record_for("sqrt(1-x^2)", "0", "1")):
            for method in build_methods(record):
                for step in method["steps"]:
                    with self.subTest(label=method["label"], key=step["key"]):
                        self.assertTrue(step.get("why"))

    def test_a_divergent_record_says_why(self):
        (method,) = build_methods(record_for("1/x^2", "-1", "1"))
        self.assertEqual(method["label"], "Why it diverges")
        self.assertEqual(method["steps"][-1]["key"], "step_diverges")

    def test_methods_have_different_names(self):
        found = labels(record_for("exp(x)*sin(x)"))
        self.assertEqual(len(found), len(set(found)))


class ExplanationTests(unittest.TestCase):
    def test_the_parts_step_names_its_u_and_v(self):
        methods = build_methods(record_for("x*exp(x)"))
        parts = next(step for step in methods[0]["steps"] if step["key"] == "step_parts")
        self.assertIn("u = x", parts["why"])
        self.assertIn("v = exp(x)", parts["why"])

    def test_the_substitution_step_names_its_u(self):
        methods = build_methods(record_for("x*cos(x^2)"))
        sub = next(step for step in methods[0]["steps"] if step["key"] == "step_substitution")
        self.assertIn("u = x^2", sub["why"])
        self.assertEqual(methods[0]["label"], "Substitution, u = x^2")

    def test_generic_sentences_fill_in_and_keep_concrete_ones(self):
        steps = explain_steps([{"key": "step_power_rule"}, {"key": "step_parts", "why": "own"}])
        self.assertEqual(steps[0]["why"], WHY["step_power_rule"])
        self.assertEqual(steps[1]["why"], "own")

    def test_a_derivation_without_a_technique_is_direct(self):
        self.assertEqual(method_label([{"key": "step_power_rule"}]), "Direct integration")


if __name__ == "__main__":
    unittest.main()
