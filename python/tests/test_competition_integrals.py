"""Integrals of the kind set in the MIT Integration Bee, each with its known value."""

import math
import time
import unittest
from unittest.mock import patch

import antiderivative_rules
import calculation
import definite_rules
import rule_answers
import symbolic_methods
from parser_utils import evaluate_symbolic_function, parse_input_to_solving
from root_substitution import nested_roots
from symbolic_service import BESIDE, MAIN

from solving import simplify

# In the browser the page keeps the time.
TIMEOUT = None if MAIN is BESIDE else 8


def exact(function, lower, upper):
    ends = [parse_input_to_solving(end) for end in (lower, upper)]
    return definite_rules.exact_value(evaluate_symbolic_function(function), *ends)


def auto(function, lower="", upper=""):
    context = calculation.read_context(function, "", lower, upper)
    path = calculation.choose_path("Auto", context)
    result = calculation.auto_result(path, context, timeout=TIMEOUT)
    return calculation.build_record(path, result, context)


def recognised(function, lower, upper):
    """The constant for the number, where the page has to stop SymPy first."""
    from symbolic_methods import numerical_fallback
    from value_recognition import _identify

    text = calculation.read_context(function, "", lower, upper)["resolved_func"]
    number, _error = numerical_fallback(text, lower, upper)
    return _identify(text, lower, upper, number)


def setUpModule():
    from symbolic_service import warm_up

    warm_up()


class DefiniteRuleTests(unittest.TestCase):
    def check(self, cases):
        for function, lower, upper, expected in cases:
            with self.subTest(function=function):
                found = exact(function, lower, upper)
                self.assertIsNotNone(found)
                wanted = complex(parse_input_to_solving(expected).evalf(25)).real
                self.assertAlmostEqual(complex(found.evalf(25)).real, wanted, places=10)

    def test_symmetry_of_the_interval(self):
        self.check(
            [
                ("1/(1+tan(x)^2017)", "0", "pi/2", "pi/4"),
                ("1/(tan(x)^sqrt(2020)+1)", "0", "pi/2", "pi/4"),
                ("sqrt(x)/(sqrt(2012-x)+sqrt(x))", "1", "2011", "1005"),
                ("floor(2023*sin(x))", "0", "2*pi", "-pi"),
                ("(1+x^2)/(x^2+x^2022)", "1/2022", "2022", "2022-1/2022"),
                ("1/((x+1)*(log(x)^2+pi^2))", "0", "inf", "1/2"),
                ("exp(2*x)*sin(sinh(x))", "-1", "1", "4*(sin(sinh(1))-sinh(1)*cos(sinh(1)))"),
            ]
        )

    def test_periods_and_full_turns(self):
        self.check(
            [
                ("abs(sin(2018*x))", "0", "2018*pi", "4036"),
                ("cos(2022*x)*sin(10050*x)/sin(50*x)*sin(10251*x)/sin(51*x)", "0", "2*pi", "6*pi"),
                (
                    "(2*cos(x)-cos(2021*x)-2*cos(2022*x)-cos(2023*x)+2)/(1-cos(2*x))",
                    "0",
                    "pi",
                    "2022*pi",
                ),
            ]
        )

    def test_floor_and_ceil(self):
        self.check(
            [
                ("floor(x*floor(x))", "0", "10", "303"),
                ("floor(x)/ceil(sqrt(x))", "0", "2025", "59730"),
                ("ceil(2025/floor(x))-floor(2025/ceil(x))", "1", "2025", "4034"),
                ("floor(sqrt(1+1/x))", "0", "1", "7/4"),
                # Its steps are at sqrt(n), not at the other solution -sqrt(n).
                ("floor(x^2)*x", "0", "3", "18"),
                ("floor(x^2)", "-2", "-1", "5-sqrt(2)-sqrt(3)-0"),
                ("1/(floor(x)^2*ceil(x)^2)", "1", "inf", "(pi^2-9)/3"),
                ("1/(x+1+floor(2*sqrt(x)))^2", "0", "inf", "2*pi^2/3-73/12"),
                ("floor(x)*x^2/(x^6-1)", "2", "inf", "log(27/14)/6"),
                ("floor(log(x-2^floor(log(x)/log(2)))/log(2))", "0", "1", "-4"),
                ("ceil(1/(ceil(x)-x))^(-ceil(x))", "0", "inf", "pi^2/6-1"),
            ]
        )

    def test_the_whole_line(self):
        self.check(
            [
                ("1/(x^2-2*x*cot(x)+csc(x)^2)", "-inf", "inf", "pi"),
                ("sech(x+tan(x))^2", "0", "inf", "1"),
                ("sech(2*x+1-1/(x-1)-2/(x+1))", "-inf", "inf", "pi/2"),
                ("((1/(x-2)+3/(x-4)+5/(x-6))^(-2)+1)^(-1)", "-inf", "inf", "9*pi"),
                (
                    "((x^3-4*x)*sin(x)+(3*x^2-4)*cos(x))/((x^3-4*x)^2+cos(x)^2)",
                    "-inf",
                    "inf",
                    "-3*pi",
                ),
                ("floor(sqrt(abs((x-1)*(x+1)/((x-2)*x*(x+2)))))", "-inf", "inf", "pi^2/3"),
                ("4*cos(4*x)/(x^4+4)", "0", "inf", "pi/(2*e^4)*(sin(4)+cos(4))"),
                ("sin(x)*sin(2*x)*sin(3*x)/x^3", "0", "inf", "pi"),
                (
                    "sin(2^x)^2*cos(3^x)^2*(4*cos(2^x)^2*(4*cos(3^x)^2-3)^2-1)",
                    "-inf",
                    "inf",
                    "1/4",
                ),
            ]
        )

    def test_a_theorem_is_not_used_where_it_does_not_apply(self):
        # x + 1/x does not run over the line once in each branch, and 1/x^2 is no simple pole.
        for function in ("exp(-(x+1/x)^2)", "1/(1+(x-1/x^2)^2)"):
            with self.subTest(function=function):
                found = exact(function, "-inf", "inf")
                if found is not None:
                    ends = (evaluate_symbolic_function(function), -math.inf, math.inf)
                    self.assertIsNot(definite_rules.agrees(found, *ends), False)
        # x*exp(-floor(x)) jumps, so its limits say nothing about the integral.
        self.assertNotEqual(exact("exp(-floor(x))", "0", "inf"), 0)

    def test_reversed_limits_change_the_sign(self):
        self.assertEqual(exact("floor(x*floor(x))", "10", "0"), -303)


class AntiderivativeRuleTests(unittest.TestCase):
    def test_forms_the_engines_miss(self):
        for function in (
            "1/((x-1)*(x^3+x)^(1/4))",
            "exp(x/2)*cos(x)/(3*cos(x)+4*sin(x))^(1/3)",
            "x^2/sqrt(4*exp(2*x)+(x^2+2*x+2)^2)",
            "x/(x^3-3*x-2)^(1/3)",
            "1/(x^4+1)^(1/4)",
            "sin(x)*sqrt(1+tan(x)^2)",
            "exp(cos(x))*cos(2*x+sin(x))",
            "atan(x)/(1-x^2)+atanh(x)/(1+x^2)",
            "tan(x)*sqrt(2+sqrt(4+cos(x)))",
            "sqrt((x^6+1)*(x^2+1))/x^3",
            "sqrt(x^4-4*x+3)",
            "sin(acosh(x))",
            "sin(101*x)*sin(x)^99",
            "sqrt(csc(x)-sin(x))",
        ):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                found = antiderivative_rules.find_antiderivative(expr)
                self.assertIsNotNone(found)
                self.assertTrue(antiderivative_rules.differentiates_back(found, expr))

    def test_an_antiderivative_does_not_jump_where_the_integrand_is_finite(self):
        for function in ("sqrt((1-x)/(1+x))", "(x^2-2)/((x^2+2)*sqrt(x^4+4))"):
            with self.subTest(function=function):
                found = antiderivative_rules.find_antiderivative(
                    evaluate_symbolic_function(function)
                )
                left, right = (found.subs("x", side).evalf() for side in (-1e-6, 1e-6))
                self.assertLess(abs(complex(right) - complex(left)), 1e-3)

    def test_huge_powers_are_not_expanded(self):
        started = time.monotonic()
        for function in (
            "x*(1-x)^2014",
            "exp(2*x)/(1-exp(x))^2024",
            "2020*sin(x)^2019*cos(x)^2019-8084*sin(x)^2021*cos(x)^2021",
            "(2017*x^2016+2018*x^2017)/(1+x^4034+2*x^4035+x^4036)",
            "(1+2*x^2022)/(x+x^2023)",
            "(tan(1012*x)+tan(1013*x))*cos(1012*x)*cos(1013*x)/cos(2025*x)",
        ):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                self.assertTrue(antiderivative_rules.needs_rules_first(expr))
                self.assertIsNotNone(antiderivative_rules.find_antiderivative(expr))
        self.assertLess(time.monotonic() - started, 5.0)

    def test_a_wrong_form_is_refused(self):
        expr = evaluate_symbolic_function("x^3")
        for form in ("x^4/4+x/10^12", "x^4"):
            self.assertFalse(
                antiderivative_rules.differentiates_back(evaluate_symbolic_function(form), expr)
            )

    def test_no_form_is_invented(self):
        for function in ("exp(-x^2)", "sin(x)/x", "1/sqrt(1+x^5)", "x^x"):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                self.assertIsNone(antiderivative_rules.find_antiderivative(expr))


class AutoTests(unittest.TestCase):
    def test_the_answer_names_its_method(self):
        record = auto("1/(1+tan(x)^2017)", "0", "pi/2")
        self.assertEqual((record["raw_type"], str(record["raw"])), ("exact", "pi/4"))
        self.assertEqual(record["exact_source"], "rules")
        from result_presenter import build_symbolic_steps

        (step,) = build_symbolic_steps(record)
        self.assertEqual(step["why"], rule_answers.METHODS["_reflection"])

    def test_wrong_engine_answers_are_replaced(self):
        for function, lower, upper, expected in (
            ("abs(sin(2018*x))", "0", "2018*pi", 4036.0),
            (
                "((x^3-4*x)*sin(x)+(3*x^2-4)*cos(x))/((x^3-4*x)^2+cos(x)^2)",
                "-inf",
                "inf",
                -3 * math.pi,
            ),
            # SymPy says nan here, which used to be shown as Divergent.
            ("exp(-x)*sqrt(1+cot(acos(exp(-x)))^2)", "0", "1", math.pi / 2 - math.asin(1 / math.e)),
        ):
            with self.subTest(function=function):
                record = auto(function, lower, upper)
                value = record["numeric_value"]
                if value is None:
                    value = float(calculation._parse_answer(str(record["raw"])).evalf())
                self.assertAlmostEqual(value, expected, places=8)

    def test_an_elementary_form_is_preferred_to_a_hypergeometric_one(self):
        self.assertNotIn("hyper", auto("1/(x^4+1)^(1/4)")["raw"])

    def test_divergent_integrals_stay_divergent_or_refused(self):
        for function, lower, upper in (
            ("1/x^2", "-1", "1"),
            ("1/x", "0", "1"),
            ("x/(1+x^2)", "0", "inf"),
            ("1/(x*log(x))", "0", "1/2"),
            ("floor(x)/x^2", "1", "inf"),
            ("tan(x)", "0", "pi/2"),
        ):
            with self.subTest(function=function):
                try:
                    shown = auto(function, lower, upper)["display_value"]
                except ValueError:
                    continue
                self.assertEqual(shown, calculation.DIVERGENT)

    def test_a_borderline_divergence_is_not_overruled_by_samples(self):
        record = auto("1/(x*log(x))", "2", "inf")
        self.assertEqual(record["display_value"], calculation.DIVERGENT)

    def test_powers_near_one_are_not_called_divergent(self):
        """The website said so of the first until 11.0. A sampled slope cannot tell."""
        for function, lower, upper, expected in (
            ("cos(x)/x^(99/100)", "0", "1", 99.76140644368783),
            ("1/x^(99/100)", "0", "1", 100),
            ("1/x^(101/100)", "1", "inf", 100),
            ("1/x^(101/100)", "0", "1", None),
            ("1/x^(99/100)", "1", "inf", None),
        ):
            with self.subTest(function=function, lower=lower):
                record = auto(function, lower, upper)
                if expected is None:
                    self.assertEqual(record["display_value"], calculation.DIVERGENT)
                    continue
                value = record["numeric_value"]
                if value is None:
                    value = float(calculation._parse_answer(str(record["raw"])).evalf())
                self.assertAlmostEqual(value, expected, places=6)

    def test_nested_roots_do_not_wait_for_sympy(self):
        for lower, upper, expected in (
            ("-8", "8", "801/140 - 1107*3**(1/3)/140"),
            ("1", "-1", "99*2**(1/3)/70"),
            ("0", "1", "-81/140"),
        ):
            with (
                self.subTest(lower=lower),
                patch("symbolic_methods.integrate", side_effect=AssertionError("asked")),
            ):
                context = calculation.read_context("(x^(1/3)-1)^(1/3)", "", lower, upper)
                found = symbolic_methods._compute_tab1_result_direct(
                    context["resolved_func"], lower, upper
                )
                self.assertEqual(found["raw_result"], expected)
                # The interval is split at the corner x = 1, so a number confirms the value.
                self.assertFalse(found["unchecked"])

    def test_which_nested_roots_the_substitution_is_for(self):
        for function, wanted in (
            ("(x^(1/3)-1)^(1/3)", True),
            ("(2-3*x^(1/5))^(2/3)*x", True),
            ("(1-x^(3/2))^(3/2)-(1-x^(2/3))^(2/3)", False),
            ("(1+x+x^(1/3))^(1/3)", False),
            ("sqrt(1+sqrt(x))", False),
            ("x^(1/3)", False),
        ):
            for lower in ("0", "-1"):
                context = calculation.read_context(function, "", lower, "1")
                expr = evaluate_symbolic_function(context["resolved_func"])
                with self.subTest(function=function, lower=lower):
                    self.assertEqual(nested_roots(expr), wanted)

    def test_values_are_recognised(self):
        for function, lower, upper, expected in (
            ("atan(x)/x", "0", "1", "Catalan"),
            ("x^2/(exp(x)-1)", "0", "inf", "2*zeta(3)"),
            ("x*(exp(-x)+1)/(exp(x)-1)", "0", "inf", "pi^2/3-1"),
            ("(1+sqrt(1-x^3))^(1/3)+(1-sqrt(1-x^3))^(1/3)", "-1/3", "1", "14/9+2/3*log(2)"),
            ("sin(3*x+cos(5*x)^4)^2", "0", "pi", "pi/2"),
            ("log(82+2*(cos(x)*sqrt(81-sin(x)^2)-sin(x)^2))", "-pi", "pi", "2*pi*log(80)"),
        ):
            with self.subTest(function=function):
                if MAIN is BESIDE:
                    found = recognised(function, lower, upper)
                else:
                    found = auto(function, lower, upper)["raw"]
                raw = parse_input_to_solving(str(found))
                gap = simplify(raw - parse_input_to_solving(expected)).evalf(20)
                self.assertLess(abs(gap), 1e-15)


if __name__ == "__main__":
    unittest.main()
