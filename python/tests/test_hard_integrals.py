"""Well-known hard integrals: Putnam, Vardi, Herglotz, Binet, Raabe and Frullani."""

import math
import unittest
from unittest.mock import patch

import antiderivative_rules
import calculation
import definite_rules
from mpmath import mp
from parser_utils import evaluate_symbolic_function, parse_input_to_solving
from value_recognition import _identify, closed_form

GOLDEN = "(1+sqrt(5))/2"
VARDI = "pi/2*log(sqrt(2*pi)*gamma(3/4)/gamma(1/4))"


def constant(text):
    """A known value; unlike a limit it may name EulerGamma."""
    return calculation._parse_answer(text.replace("^", "**")).evalf(30)


class RuleTests(unittest.TestCase):
    def check(self, cases):
        for function, lower, upper, expected in cases:
            with self.subTest(function=function):
                ends = [parse_input_to_solving(end) for end in (lower, upper)]
                found = definite_rules.exact_value(evaluate_symbolic_function(function), *ends)
                self.assertIsNotNone(found)
                self.assertLess(abs(found.evalf(30) - constant(expected)), 1e-20)

    def test_a_wave_that_shrinks_by_the_same_factor_every_period(self):
        self.check(
            [
                ("exp(-2*x)*abs(sin(x))", "0", "inf", "(exp(2*pi)+1)/(5*(exp(2*pi)-1))"),
                ("exp(-x)*abs(cos(x))", "0", "inf", "1/2+1/(2*sinh(pi/2))"),
                ("2^(-x)*abs(sin(pi*x))", "1", "inf", "3*pi/(2*(pi^2+log(2)^2))"),
            ]
        )

    def test_a_square_root_of_a_square_is_an_absolute_value(self):
        # F(b) - F(a) gave 0 for the first one, as the antiderivative jumps between the limits.
        self.check(
            [
                ("sqrt(3+3*cos(2*x))", "0", "2*pi", "4*sqrt(6)"),
                ("sqrt(3+3*cos(3*x))", "-pi", "pi/3", "8*sqrt(6)/3"),
                ("sqrt(2-2*sin(3*x))", "0", "2*pi", "8"),
                ("sqrt(1+sin(x))", "0", "2*pi", "4*sqrt(2)"),
                ("sqrt(x^2-2*x+1)", "0", "3", "5/2"),
                ("x*sqrt(1-cos(x))", "0", "2*pi", "4*sqrt(2)*pi"),
            ]
        )

    def test_limits_across_a_jump_need_a_number_that_agrees(self):
        x = evaluate_symbolic_function("x")
        expr = evaluate_symbolic_function("sqrt(3+3*cos(2*x))")
        ends = [parse_input_to_solving(end) for end in ("0", "2*pi")]
        with (
            patch("symbolic_methods.safe_integrate", side_effect=ValueError),
            patch("definite_rules._between_limits", return_value=x - x),
            patch("definite_rules.agrees", return_value=None),
        ):
            self.assertIsNone(definite_rules._Search().plain(expr, *ends))

    def test_floor_of_a_sum_with_whole_terms(self):
        nested = "floor(ceil(x))+ceil(floor(x))+floor(x-floor(x))+ceil(x-floor(x))"
        self.check(
            [
                (nested, "0", "1000", "1001000"),
                ("floor(x-floor(x)+1/2)", "0", "1000", "500"),
            ]
        )

    def test_thousands_of_logarithms_that_make_one_factorial(self):
        self.check([("(x-floor(x))/x", "1", "2022", "2021-2021*log(2022)+loggamma(2022)")])
        context = calculation.read_context("(x-floor(x))/x", "", "1", "2022")
        path = calculation.choose_path("Auto", context)
        result = calculation.auto_result(path, context, timeout=8)
        record = calculation.build_record(path, result, context)
        self.assertIn("log(factorial(2021))", record["raw"])

    def test_quotients_of_waves_and_nested_roots(self):
        self.check(
            [
                (
                    "(sin(20*x)+sin(19*x))/(cos(20*x)+cos(19*x))",
                    "0",
                    "pi/100",
                    "-2*log(cos(39*pi/200))/39",
                ),
                (
                    "(cos(23*x)-cos(24*x))/(sin(24*x)-sin(23*x))",
                    "0",
                    "1/20",
                    "-2*log(cos(47/40))/47",
                ),
                (
                    "sqrt(x^2+1+sqrt(x^4+x^2+1))",
                    "-1/2",
                    "1/2",
                    "sqrt(7)/(2*sqrt(2))+3/(4*sqrt(2))*log((sqrt(7)+2)/sqrt(3))",
                ),
            ]
        )

    def test_frullani(self):
        self.check(
            [
                ("(atan(pi*x)-atan(x))/x", "0", "inf", "pi*log(pi)/2"),
                ("(exp(-2*x)-exp(-5*x))/x", "0", "inf", "log(5/2)"),
                ("(exp(-x^2)-exp(-3*x^2))/x", "0", "inf", "log(3)/2"),
                ("(tanh(3*x)-tanh(x))/x", "0", "inf", "log(3)"),
                ("(exp(-x)-2*exp(-2*x)+exp(-3*x))/x", "0", "inf", "2*log(2)-log(3)"),
                ("(1/(1+x^2)-1/(1+4*x^2))/x", "0", "inf", "log(2)"),
            ]
        )

    def test_frullani_needs_both_limits_and_equal_shapes(self):
        for function in ("(sin(2*x)-exp(-x))/x", "(exp(-x)-2*exp(-2*x))/x", "(x-atan(x))/x"):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                ends = (parse_input_to_solving("0"), parse_input_to_solving("inf"))
                search = definite_rules._Search()
                self.assertIsNone(definite_rules._frullani(search, expr, *ends, 0))


class AntiderivativeTests(unittest.TestCase):
    def test_short_forms(self):
        for function in (
            "sqrt(1-sin(2*x))",
            "sqrt(1+sin(x))",
            "sqrt(3-3*sin(4*x))",
            "1/sqrt(1+sin(2*x))",
            "tan(x)*log(abs(sec(x)))",
            "log(abs(x))^2",
            "log(abs(x-1))/(x-1)",
            "x*log(abs(x+2))",
            "cot(x)*log(abs(sin(x)))",
            "sqrt(x/(1-x^3))",
            "sqrt(x/(4+x^3))",
            "sqrt(x^3/(1-x^5))",
            "(sin(20*x)+sin(19*x))/(cos(20*x)+cos(19*x))",
            "sqrt(x^2+1+sqrt(x^4+x^2+1))",
            "sqrt(x+sqrt(x^2-1))",
        ):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                found = antiderivative_rules.find_antiderivative(expr)
                self.assertIsNotNone(found)
                self.assertTrue(antiderivative_rules.differentiates_back(found, expr))
                self.assertLess(found.count_ops(), 90)

    def test_rational_functions_of_x_and_a_root(self):
        for function in (
            "1/(x+sqrt(x^2-x+1))",
            "1/(1+sqrt(x^2+2*x+2))",
            "x/(x+sqrt(1+x^2))",
            "1/(1+sqrt(1-2*x-x^2))",
            "sqrt(x^2+x+1)/(x+1)^2",
        ):
            with self.subTest(function=function):
                expr = evaluate_symbolic_function(function)
                found = antiderivative_rules.find_antiderivative(expr)
                self.assertIsNotNone(found)
                self.assertTrue(antiderivative_rules.differentiates_back(found, expr))

    def test_a_quartic_whose_root_has_a_unit(self):
        # Only the right constant in the numerator gives an elementary integral.
        good = evaluate_symbolic_function("x/sqrt(x^4+10*x^2-96*x-71)")
        found = antiderivative_rules.find_antiderivative(good)
        self.assertIsNotNone(found)
        self.assertTrue(antiderivative_rules.differentiates_back(found, good))
        for function in ("x/sqrt(x^4+10*x^2-96*x-72)", "(x+1)/sqrt(x^4+10*x^2-96*x-71)"):
            expr = evaluate_symbolic_function(function)
            self.assertIsNone(antiderivative_rules.find_antiderivative(expr))

    def test_a_sign_change_inside_the_interval_is_counted(self):
        for function, lower, upper, expected in (
            ("sqrt(1-sin(2*x))", "0", "pi", "2*sqrt(2)"),
            ("sqrt(1-sin(2*x))", "0", "pi/4", "sqrt(2)-1"),
            ("sqrt(1+sin(x))", "0", "2*pi", "4*sqrt(2)"),
            ("tan(x)*log(abs(sec(x)))", "2*pi/3", "5*pi/6", "log(2/sqrt(3))^2/2-log(2)^2/2"),
            ("log(abs(x))^2", "-1", "2", "2*log(2)^2-4*log(2)+6"),
        ):
            with self.subTest(function=function, upper=upper):
                context = calculation.read_context(function, "", lower, upper)
                path = calculation.choose_path("Auto", context)
                result = calculation.auto_result(path, context, timeout=8)
                record = calculation.build_record(path, result, context)
                self.assertIn(record["raw_type"], ("exact", "recognized"))
                gap = constant(str(record["raw"])) - constant(expected)
                self.assertLess(abs(complex(gap)), 1e-15)


class LongNumberTests(unittest.TestCase):
    def test_a_power_with_thousands_of_digits_is_written_as_a_power(self):
        context = calculation.read_context("x^2024*log(x)/log(2024)", "", "0", "2024")
        path = calculation.choose_path("Auto", context)
        result = calculation.auto_result(path, context, timeout=8)
        record = calculation.build_record(path, result, context)
        self.assertEqual(record["raw_type"], "exact")
        self.assertIn("2024**2025", record["raw"])
        self.assertLess(len(record["raw"]), 80)
        value = constant(record["raw"])
        wanted = constant("2024^2025/2025-2024^2025/(2025^2*log(2024))")
        self.assertLess(abs(value / wanted - 1), 1e-20)

    def test_printing(self):
        from solving import Integer, Rational, latex, sstr

        self.assertEqual(sstr(Integer(2024) ** 2025), "2024**2025")
        self.assertEqual(sstr(-8 * Integer(2024) ** 2025), "-8*2024**2025")
        self.assertEqual(sstr(Integer(math.factorial(2021))), "factorial(2021)")
        self.assertEqual(latex(Integer(math.factorial(2021))), "2021!")
        self.assertEqual(latex(Integer(3) ** 5000 / 7), r"\frac{3^{5000}}{7}")
        self.assertEqual(sstr(Integer(2) ** 100), str(2**100))
        self.assertEqual(sstr(Rational(1, 3)), "1/3")
        for value in (
            Integer(math.factorial(1500)),
            Integer(2024) ** 2025,
            Rational(5 * 3**4000, 2**6000),
        ):
            self.assertEqual(calculation._parse_answer(sstr(value)), value)
            self.assertEqual(calculation._parse_answer(sstr(1 / value)), 1 / value)


class RecognitionTests(unittest.TestCase):
    def check(self, cases):
        for function, lower, upper, expected in cases:
            with self.subTest(function=function):
                wanted = constant(expected)
                found = _identify(function, lower, upper, float(wanted))
                self.assertIsNotNone(found)
                self.assertLess(abs(constant(found) - wanted), 1e-24)

    def test_logarithms_of_waves(self):
        self.check(
            [
                ("log(sin(x))^2", "0", "pi/2", "pi*log(2)^2/2+pi^3/24"),
                ("log(cos(x))*log(sin(x))", "0", "pi/2", "pi*log(2)^2/2-pi^3/48"),
                ("log(tan(x))^2", "0", "pi/2", "pi^3/8"),
            ]
        )

    def test_mixed_constants(self):
        self.check(
            [
                (
                    "log(sin(x))^3",
                    "0",
                    "pi/2",
                    "-pi*log(2)^3/2-pi^3*log(2)/8-3*pi*zeta(3)/4",
                ),
                ("x^2/(exp(x)-1)^2", "0", "inf", "pi^2/3-2*zeta(3)"),
                ("atan(x)^2", "0", "1", "pi^2/16+pi*log(2)/4-Catalan"),
                ("asin(x)^2/x^2", "0", "1", "4*Catalan-pi^2/4"),
                ("log(1+x^3)/(1+x^3)", "0", "inf", "pi*log(3)/sqrt(3)-pi^2/9"),
                ("sin(x)/(exp(x)-1)", "0", "inf", "pi/(2*tanh(pi))-1/2"),
                ("cos(x)/cosh(x)", "0", "inf", "pi/(2*cosh(pi/2))"),
            ]
        )

    def test_gamma_function_and_euler_constant(self):
        self.check(
            [
                ("log(gamma(x))", "0", "1", "log(2*pi)/2"),
                ("log(gamma(x+1))", "0", "1", "log(2*pi)/2-1"),
                ("x/(exp(2*pi*x)-1)/(1+x^2)", "0", "inf", "EulerGamma/2-1/4"),
                ("1/log(x)+1/(1-x)", "0", "1", "EulerGamma"),
                ("log(log(tan(x)))", "pi/4", "pi/2", VARDI),
                ("log(x)/cosh(x)", "0", "inf", f"2*{VARDI}"),
                (
                    "log(log(1/x))/(1+x+x^2)",
                    "0",
                    "1",
                    "pi/sqrt(3)*log((2*pi)^(1/3)*gamma(2/3)/gamma(1/3))",
                ),
                ("1/sqrt(cos(x))", "0", "pi/2", "gamma(1/4)^2/(2*sqrt(2*pi))"),
            ]
        )

    def test_bessel_functions_and_powers_of_e_to_the_pi(self):
        self.check(
            [
                ("exp(sin(x))", "0", "2*pi", "2*pi*besseli(0,1)"),
                ("sin(x)*sin(sin(x))", "0", "pi", "pi*besselj(1,1)"),
                ("cos(2*sin(x))", "0", "pi", "pi*besselj(0,2)"),
                ("exp(2*cos(x))*cos(x)", "0", "pi", "pi*besseli(1,2)"),
                ("log(gamma(x))*sin(2*pi*x)", "0", "1", "(EulerGamma+log(2*pi))/(2*pi)"),
                ("exp(x)*(1+sin(x))/(1+cos(x))", "0", "pi/2", "exp(pi/2)"),
            ]
        )

    def test_glaisher_and_the_trilogarithm(self):
        self.check(
            [
                ("x*log(gamma(x))", "0", "1", "log(2*pi)/4-log(Glaisher)"),
                (
                    "atan(x)*log(1+x^2)/x",
                    "0",
                    "1",
                    "pi^3/16+pi*log(2)^2/8+Catalan*log(2)-2*im(polylog(3,1+I))",
                ),
            ]
        )

    def test_logarithms_and_arctangents_of_roots(self):
        self.check(
            [
                (
                    "log(1+x^(2+sqrt(3)))/(1+x)",
                    "0",
                    "1",
                    "pi^2/12*(1-sqrt(3))+log(2)*log(1+sqrt(3))",
                ),
                (
                    "sqrt((1+x)/(1-x))*log((2*x^2+2*x+1)/(2*x^2-2*x+1))/x",
                    "-1",
                    "1",
                    f"4*pi*atan(1/sqrt({GOLDEN}))",
                ),
                ("atan(x)/(x*sqrt(1-x^2))", "0", "1", "pi/2*log(1+sqrt(2))"),
                ("log(3+cos(x))", "0", "pi", "pi*log((3+2*sqrt(2))/2)"),
                ("1/(sin(x)+sec(x))", "0", "pi/2", "log(2+sqrt(3))/sqrt(3)"),
                ("1/(sin(x)+cos(x))", "0", "pi/2", "sqrt(2)*log(1+sqrt(2))"),
                ("log(x)*log(1+x)", "0", "1", "2-2*log(2)-pi^2/12"),
            ]
        )

    def test_a_rational_function_uses_its_poles(self):
        # Its poles are so near the real line that quadrature loses the digits.
        self.check(
            [
                (
                    "(x^8-4*x^6+9*x^4-5*x^2+1)/(x^12-10*x^10+37*x^8-42*x^6+26*x^4-8*x^2+1)",
                    "0",
                    "inf",
                    "pi/2",
                ),
                ("1/(1+10^6*(x-1/2)^2)", "-inf", "inf", "pi/1000"),
            ]
        )

    def test_the_poles_give_the_same_value_as_an_antiderivative(self):
        from value_recognition import _rational_integral

        for function, lower, upper, expected in (
            ("1/(1+10^6*(x-1/2)^2)", "0", "1", "atan(500)/500"),
            ("1/(1+10^6*(x-1/2)^2)", "1", "0", "-atan(500)/500"),
            ("(x+3)/(x^3+x^2+x+1)", "0", "2", "log(3)-log(5)/2+2*atan(2)"),
            ("1/(x^2-2*x+5)", "-inf", "1", "pi/4"),
            ("1/(x*(x+1))", "1", "inf", "log(2)"),
        ):
            with self.subTest(function=function, lower=lower), mp.workdps(90):
                ends = [mp.mpf(end) for end in (lower, upper)]
                found = _rational_integral(evaluate_symbolic_function(function), *ends)
                self.assertLess(abs(found - mp.mpmathify(constant(expected))), 1e-24)

    def test_a_pole_on_the_interval_is_left_to_the_quadrature(self):
        from value_recognition import _rational_integral

        for function, lower, upper in (
            ("1/(x-1/2)", "0", "1"),
            ("1/x", "0", "1"),
            ("1/(x^2-2)", "0", "inf"),
            ("x/(1+x^2)", "0", "inf"),
            ("1/(1+x^2)^2", "0", "1"),
            ("sin(x)", "0", "1"),
        ):
            with self.subTest(function=function), mp.workdps(90):
                expr = evaluate_symbolic_function(function)
                ends = [mp.mpf(lower), mp.inf if upper == "inf" else mp.mpf(upper)]
                self.assertIsNone(_rational_integral(expr, *ends))

    def test_a_number_without_a_form_stays_a_number(self):
        with mp.workdps(60):
            values = [
                mp.quad(lambda x: x ** (-x), [0, 1]),
                mp.quad(lambda x: mp.exp(-x * x), [0, 1]),
                mp.quad(lambda x: mp.sin(x) / x, [0, 1]),
                mp.quad(lambda x: mp.sqrt(1 + x**3), [0, 2]),
                mp.quad(lambda x: mp.cos(mp.sin(x)) * x, [0, 1]),
                *(mp.sin(k) * mp.besselj(0, k) + k / mp.mpf(7) for k in range(1, 30)),
            ]
        with mp.workdps(42):
            for value in values:
                with self.subTest(value=mp.nstr(value, 12)):
                    self.assertIsNone(closed_form(+value))


if __name__ == "__main__":
    unittest.main()
