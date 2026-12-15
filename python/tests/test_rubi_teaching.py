"""Exercise whole parameterised rule families and the result workspace."""

import unittest
from unittest.mock import patch

import calculation
from mpmath import mp
from parser_utils import evaluate_symbolic_function, x_sym
from result_presenter import build_symbolic_steps
from step_explainer import build_steps_for_record
from symbolic_methods import safe_integrate
from teaching_steps import derive_rubi_antiderivative

from locales.en import UI
from solving import Integral, lambdify


def exercises():
    for scale, shift, degree in ((1, 0, 3), (2, 1, 4), (3, -1, 5), (-2, 2, 6)):
        angle = f"({scale}*x+({shift}))"
        affine = f"({scale}*x+5)"
        positive = f"({abs(scale)}*x^2+{shift}*x+5)"
        yield f"sin({angle})*cos({scale + 1}*x+1)", "step_rubi_product_to_sum"
        yield f"sin({angle})^{2 * degree - 1}*cos({angle})^2", "step_rubi_trig_substitution"
        yield f"tan({angle})^{degree}", "step_rubi_reduce_trig"
        yield f"tan({angle})^4*sec({angle})^4", "step_rubi_trig_substitution"
        yield f"cot({angle})^4*csc({angle})^3", "step_rubi_trig_identity"
        yield f"x^{2 * degree - 1}*(4+{abs(scale)}*x^{degree})^(2/3)", "step_rubi_binomial"
        yield f"x^{degree}*sqrt({affine})", "step_rubi_binomial"
        yield f"({shift}+x)/{positive}^{degree}", "step_rubi_reduce_quadratic"
        yield f"{affine}^2*log({affine})^{degree}", "step_rubi_reduce_log"
        yield f"log({affine})^{degree}/{affine}", "step_rubi_log_substitution"
        yield f"x^{degree}*exp({angle})", "step_parts_formula"
        yield f"x^{degree}*sinh({angle})", "step_parts_formula"
        yield f"x^{degree}*cos({angle})", "step_parts_formula"


class RubiTeachingTests(unittest.TestCase):
    def test_generalised_rules_have_verified_derivatives(self):
        for equation, key in exercises():
            with self.subTest(equation=equation):
                expr = evaluate_symbolic_function(equation)
                lesson = derive_rubi_antiderivative(expr, x_sym)
                self.assertIsNotNone(lesson)
                primitive, steps = lesson
                self.assertIn(key, [step["key"] for step in steps])
                expected = lambdify(x_sym, expr, "mpmath")
                evaluate = lambdify(x_sym, primitive, "mpmath")
                with mp.workdps(36):
                    for point in (mp.mpf("0.17"), mp.mpf("0.26")):
                        self.assertTrue(
                            mp.almosteq(
                                mp.diff(evaluate, point),
                                expected(point),
                                rel_eps=mp.mpf("1e-27"),
                            )
                        )

    def test_show_steps_receives_rubi_across_calculation_paths(self):
        examples = [
            ("sin(2*x)*cos(3*x)", "", "", "step_rubi_product_to_sum"),
            ("x^5*sqrt(4+3*x^3)", "0", "1", "step_rubi_binomial"),
            ("(x+1)/(x^2+2*x+3)^3", "1", "0", "step_rubi_reduce_quadratic"),
            ("log(3*x+4)^4/(3*x+4)", "", "", "step_rubi_log_substitution"),
            ("csc(3*x)^5", "", "", "step_rubi_reduce_trig"),
        ]
        for equation, lower, upper, key in examples:
            with self.subTest(equation=equation):
                ctx = calculation.read_context(equation, "", lower, upper)
                out = calculation.auto_result("exact", ctx, timeout=None)
                record = calculation.build_record("exact", out, ctx)
                self.assertEqual(record["raw_type"], "exact")
                self.assertIn(key, [step["key"] for step in build_symbolic_steps(record)])
                self.assertIn(UI[key], build_steps_for_record(record))

    def test_unevaluated_integral_can_use_verified_rubi_answer(self):
        expr = evaluate_symbolic_function("tan(x)^5")
        with patch("symbolic_methods.integrate", return_value=Integral(expr, x_sym)):
            answer = safe_integrate(expr, x_sym)
        self.assertFalse(answer.has(Integral))
