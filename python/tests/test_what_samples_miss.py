"""Features of an integrand that no sample shows: narrow periods and peaks, faint poles, poles
far out, waves that hide between samples and tails below the range of floats. The right values
come from Fourier series, substitutions and special functions, not from this program."""

import unittest
from unittest import mock

import calculation
import web_api
from integral_analysis import analyze_bounds
from parser_utils import evaluate_symbolic_function, x_sym
from result_presenter import _breaks, _jumps_at, build_result_summary
from symbolic_methods import numerical_fallback
from value_recognition import _identify
from verification import settle

DIVERGENT = "divergent"


def solved(function, lower="", upper=""):
    started = web_api.start({"function": function, "lower": lower, "upper": upper})
    context, path = started["context"], started["path"]
    result = calculation.auto_result(path, context, timeout=None)
    record = calculation.build_record(path, result, context)
    return record, build_result_summary(record)


class WhatSamplesMissTests(unittest.TestCase):
    def check(self, cases, digits=9):
        for (function, lower, upper), value in cases.items():
            with self.subTest(function=function, lower=lower, upper=upper):
                record, summary = solved(function, lower, upper)
                if value == DIVERGENT:
                    self.assertEqual(summary["result"].get("text_key"), DIVERGENT)
                    continue
                shown = record["numeric_value"]
                self.assertIsNotNone(shown, summary)
                self.assertLessEqual(abs(shown - value), 10**-digits * abs(value))

    def test_periods_with_a_narrow_part(self):
        self.check(
            {
                ("1/(x^2*(1.0001+cos(x)))", "1", "inf"): 55.8992651841499171,
                ("1/(x^2*(1.001+sin(x)))", "1", "inf"): 9.39726868885386119,
                ("1/(x^2*(2+sign(sin(x))))", "1", "inf"): 0.480423733435101062,
            },
            digits=8,
        )

    def test_peaks_of_any_inner_function(self):
        self.check(
            {
                ("1+exp(-10^6*(sin(x)-1/3)^2)", "0", "1"): 1.00187997193299499,
                ("x+exp(-10^6*(sqrt(x)-1/2)^2)", "0", "1"): 0.501772453850905516,
                ("1+10^6*exp(-10^12*(exp(x)-2)^2)", "0", "1"): 1.88622692545286879,
                ("exp(-10^8*(ln(x)-1)^2)", "1", "4"): 0.000481802910467714313,
                ("1+10^4*exp(10^8*(cos(x-1)-1))", "0", "2"): 4.50662827776428586,
            }
        )

    def test_flat_peaks_and_decimal_coefficients(self):
        self.check(
            {
                ("1+10^6*exp(-(10^6*(x-1/3))^10)", "0", "1"): 2.90270153973374637,
                ("1+10^5/(1+(10^5*(x-1/3))^10)", "0", "1"): 3.03328147692610393,
                ("10000*exp(-(10^4*(x-(0.878)))^4)+x", "-2", "3"): 4.31280495411095416,
                ("exp(-(10^3*(x-(-1.9)))^4)+cos(x)", "-4", "0"): -0.754989690353817297,
            }
        )

    def test_faint_poles(self):
        self.check(
            dict.fromkeys(
                [
                    ("1+exp(-x^2)/(x-12)", "12", "13"),
                    ("1+exp(-100*x)/(x-1)", "1", "2"),
                    ("sin(x)+exp(-x)/(x-100)", "0", "200"),
                    ("1/sqrt(x-pi)+exp(-100)/(x-pi)", "pi", "4"),
                ],
                DIVERGENT,
            )
        )

    def test_poles_far_out(self):
        self.check(
            dict.fromkeys(
                [
                    ("exp(-x)/(x-60+cos(x))", "0", "inf"),
                    ("exp(-x)/(x*ln(x)-300)", "2", "inf"),
                    ("1/(x^4*(x-100-sin(x)))", "1", "inf"),
                    ("tan(2*x+1/3)", "0", "30"),
                    ("tan(50*x+1)", "0", "1"),
                ],
                DIVERGENT,
            )
        )

    def test_a_limit_that_is_a_singular_point_written_differently(self):
        self.check({("exp(1/(x-1))", "0", "ln(exp(1)*2)-ln(2)"): 0.148495506775922048})
        body = "exp(1/(x-sqrt(2)-sqrt(3)))/(x-sqrt(2)-sqrt(3))^2"
        self.check({(body, "1", "sqrt(5+2*sqrt(6))"): 0.627553830317468675})

    def test_waves_keep_their_sign_and_size(self):
        self.check(
            {
                ("abs(sin(25*x))/x", "1", "inf"): DIVERGENT,
                ("(1+sign(sin(33*x)))/x", "1", "inf"): DIVERGENT,
            }
        )

    def test_verdicts_beside_the_borderline(self):
        """Areas like n^-1.002 or 1/(n sqrt(ln n)): a wrong verdict is worse than none."""
        for function, lower, upper, wrong in (
            ("exp(-x*sin(x)^2)/x^(502/1000)", "1", "inf", "divergent"),
            ("exp(-sin(1/x)^2/x)/x^(1498/1000)", "0", "1", "divergent"),
            ("cosh(sin(x)+1/x)/(x*sqrt(ln(x+1)))", "1", "inf", "convergent"),
            ("cosh(sin(1/x)+x)/(x*sqrt(ln(1+1/x)))", "0", "1", "convergent"),
            ("1/(x^2+cosh(sin(x)))+cos(88*x)", "1", "inf", "convergent"),
        ):
            report = analyze_bounds(function, lower, upper)
            self.assertNotEqual(report["convergence"], wrong, function)

    def test_what_changes_only_far_out_or_is_tiny(self):
        for function in (
            "(1+sign(ln(x)-60))/x+1/x^2",
            "1/(x^2+1)+(1+sign(x-10^25))/x",
            "(atan(sin(x))+10^(-20))/x",
            "(cos(x)+x/10^20)/x",
        ):
            report = analyze_bounds(function, "1", "inf")
            self.assertEqual(report["convergence"], "divergent", function)
        for function in ("atan(sin(2*x+1))/x", "(cos(2*x)+cos(3*x))/x", "abs(ln(x)-3)/x^2"):
            report = analyze_bounds(function, "1", "inf")
            self.assertEqual(report["convergence"], "convergent", function)

    def test_narrow_places_of_every_kind(self):
        for function, upper, value in (
            ("1+10^3*cos(x-1/3)^(10^8)", "1", 1.25066282683644),
            ("1+sin(x)^1000000", "3", 3.00250662764798),
            ("2+1000*max(0,1-10^6*abs(x-1/3))", "1", 2.001),
            ("1+10^4*exp(-10^8*(x-floor(x)-1/3)^2)", "3", 8.31736155271655),
        ):
            number = numerical_fallback(function, "0", upper)[0]
            self.assertAlmostEqual(number, value, 9, function)

    def test_more_peaks_than_can_be_divided_at(self):
        for function in ("1+10^3*exp(10^6*(cos(20*x)-1))", "1+10^3*exp(10^6*(cos(200*x)-1))"):
            with self.assertRaises(ValueError):
                numerical_fallback(function, "0", "100")
        # Broad waves are no trouble.
        self.assertAlmostEqual(
            numerical_fallback("exp(cos(x))", "0", "100")[0], 125.8996953323925, 8
        )

    def test_poles_on_both_sides_of_0_do_not_cancel(self):
        function = "x/(x^6-3*x^2-1)"
        report = analyze_bounds(function, "-2", "2")
        self.assertEqual([point["kind"] for point in report["points"]], ["pole", "pole"])
        # Nor when the analysis could not judge them.
        context = {"resolved_func": function, "lower": "-2", "upper": "2"}
        unclear = {"points": [{"kind": "unclear", "x": -1.3709067224183478, "text": "-1.37"}]}
        with self.assertRaises(ValueError):
            settle("exact", context, {"type": "exact", "raw": "0"}, unclear)

    def test_an_exact_zero_needs_a_reason(self):
        self.assertNotEqual(_identify("exp(cos(x))*cos(23*x)", "0", "2*pi", 0.0), "0")
        self.assertNotEqual(_identify("exp(cos(x))*cos(30*x)", "0", "2*pi", 0.0), "0")
        self.assertEqual(_identify("exp(cos(x))*sin(3*x)", "0", "2*pi", 0.0), "0")

    def test_jumps_of_an_antiderivative(self):
        for function, primitive, jumps in (
            ("sqrt(x^2+x^4)", "(x^4+x^2)^(3/2)/(3*x^3)", True),
            ("sqrt(sin(x)^2)", "-sqrt(sin(x)^2)/tan(x)", True),
            ("floor(x)", "x*floor(x)", True),
            ("floor(x)", "x*floor(x)-floor(x)*(floor(x)+1)/2", False),
            ("1/x^2", "-1/x", False),
        ):
            integrand, formula = map(evaluate_symbolic_function, (function, primitive))
            found = [
                point
                for point in _breaks(formula, integrand)
                if integrand.subs(x_sym, point).is_finite is not False and _jumps_at(formula, point)
            ]
            self.assertEqual(bool(found), jumps, primitive)

    def test_no_number_when_the_sum_over_the_periods_has_no_time(self):
        with mock.patch("wave_sums.number", return_value=None), self.assertRaises(ValueError):
            numerical_fallback("exp(1000*(cos(x-1/3)-1))/x^2", "1", "inf")

    def test_squares_of_waves_beside_a_point(self):
        report = analyze_bounds("sin(4/x+4)^2/((1/x)^(1/4)+sin(4/x+4)+4)/x^2", "0", "1/25")
        self.assertEqual(report["convergence"], "divergent")

    def test_peaks_that_become_ever_narrower(self):
        for function, expected in {
            "1/cosh(x*sin(x))": "divergent",
            "1/cosh((x/3+1/7)*sin(x/3+1/7))": "divergent",
            "exp(-(5-2*x)^2*cos(5-2*x)^2)": "divergent",
            "exp(-x^4*cos(x)^2)": "convergent",
        }.items():
            report = analyze_bounds(function, "1", "inf")
            self.assertEqual(report["convergence"], expected, function)

    def test_waves_that_cancel_at_a_point_are_no_pole(self):
        for function in (
            "atan(x^(1/3)*sin(2/x+5))/x^2",
            "(sin(2/x+1)^3/((1/x)^(11/20)+sin(2/x+1)+4))/x^2",
        ):
            report = analyze_bounds(function, "0", "1/31")
            self.assertNotEqual(report["convergence"], "divergent", function)

    def test_tiny_tails(self):
        self.check(
            {
                ("exp(-x^2)", "25", "inf"): 7.35583641849880758e-274,
                ("exp(-x^4)", "5", "inf"): 7.35290228271597078e-275,
                ("x^2*exp(-x^2)", "25", "inf"): 4.6047477367115001573e-271,
                ("1-tanh(x)", "50", "inf"): 3.72007597602083596e-44,
                ("1/(x^3+x)", "10^20", "inf"): 5e-41,
                ("exp(-x^2)/(1+x)", "9", "inf"): 3.64644049262525519e-38,
                ("exp(-x^2)*cos(x)", "9", "inf"): -3.41323711443206663e-37,
            }
        )


if __name__ == "__main__":
    unittest.main()
