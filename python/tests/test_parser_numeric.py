import math
import unittest

from formatting import pretty_math_str
from numeric_methods import build_numeric_callable, compute_numerical_integral
from parameter_utils import resolve_function_text
from parser_utils import evaluate_symbolic_function, parse_input_to_float, parse_input_to_solving


class ParserNumericTests(unittest.TestCase):
    def test_parse_constants_and_implicit_multiplication(self):
        self.assertAlmostEqual(parse_input_to_float("pi"), math.pi)
        self.assertEqual(str(parse_input_to_solving("2pi")), "2*pi")

    def test_reject_unknown_variables_in_function(self):
        with self.assertRaises(ValueError):
            evaluate_symbolic_function("x + y")

    def test_typed_and_pasted_characters_are_understood(self):
        for text, expected in (
            ("|x|", "Abs(x)"),
            ("|x-1|+|x|", "Abs(x) + Abs(x - 1)"),
            ("||x|-1|", "Abs(Abs(x) - 1)"),
            ("2|x|", "2*Abs(x)"),
            ("sin|x|", "sin(Abs(x))"),
            ("x²+x¹⁰", "x**10 + x**2"),
            ("（x＋1）＾2", "(x + 1)**2"),
            ("−x×2÷4", "-x/2"),
            ("π*x", "pi*x"),
        ):
            with self.subTest(text=text):
                self.assertEqual(str(evaluate_symbolic_function(text)), expected)
        self.assertEqual(parse_input_to_float("oo"), math.inf)
        self.assertEqual(parse_input_to_float("∞"), math.inf)
        # A full-width comma, semicolon or equals sign from a Chinese keyboard.
        self.assertEqual(resolve_function_text("a*x+b", "a=1，b=2"), "x + 2")
        self.assertEqual(resolve_function_text("a*x", "a＝3；"), "3*x")

    def test_limits_must_be_real(self):
        # 1/0 used to stop the calculation with a TypeError.
        for text in ("1/0", "sqrt(-1)", "0/0"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "Enter a real number"):
                parse_input_to_float(text)

    def test_gamma_and_error_functions_are_available(self):
        for text, at_half in (
            ("gamma(x)", math.gamma(0.5)),
            ("erf(x)", math.erf(0.5)),
            ("erfc(x)", math.erfc(0.5)),
        ):
            with self.subTest(text=text):
                function = build_numeric_callable(evaluate_symbolic_function(text))
                self.assertAlmostEqual(float(function(0.5)), at_half, places=12)
                values = function([0.5, 2.0])
                self.assertAlmostEqual(
                    float(values[1]),
                    {"gamma(x)": 1.0, "erf(x)": math.erf(2), "erfc(x)": math.erfc(2)}[text],
                )

    def test_unknown_names_are_named_in_the_error(self):
        # These all used to say "name 'Symbol' is not defined".
        for call, message in (
            (lambda: evaluate_symbolic_function("sin(t)"), "Only variable x is allowed"),
            (lambda: parse_input_to_solving("2*y"), "does not allow variables"),
            (lambda: resolve_function_text("a*x", ""), "Missing parameter values for: a"),
            (lambda: evaluate_symbolic_function("polylog(x)"), "Unknown function: polylog"),
            (lambda: resolve_function_text("2*f(x)", ""), "Unknown function: f"),
            (lambda: resolve_function_text("a*g(x)", "a=2"), "Unknown function: g"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                call()
        self.assertEqual(resolve_function_text("a(x+1)", "a=2"), "2*x + 2")

    def test_reciprocal_and_arc_named_functions_are_accepted(self):
        expr = evaluate_symbolic_function("sec(x)^2 + cot(x)*csc(x) + coth(x)")
        func = build_numeric_callable(expr)
        expected = 1 / math.cos(1) ** 2 + math.cos(1) / math.sin(1) ** 2 + 1 / math.tanh(1)
        self.assertAlmostEqual(float(func(1.0)), expected, places=12)
        self.assertEqual(
            evaluate_symbolic_function("arctan(x)"), evaluate_symbolic_function("atan(x)")
        )
        self.assertEqual(
            evaluate_symbolic_function("arcsin(x)"), evaluate_symbolic_function("asin(x)")
        )

    def test_only_the_constant_pi_is_written_as_a_symbol(self):
        from solving import elliptic_pi, expint, pi

        x = evaluate_symbolic_function("x")
        self.assertEqual(pretty_math_str(pi * x), "π*x")
        self.assertEqual(pretty_math_str(expint(1, x)), "expint(1, x)")
        self.assertEqual(pretty_math_str(elliptic_pi(x, 2)), "elliptic_pi(x, 2)")

    def test_simpson_integrates_quadratic(self):
        expr = evaluate_symbolic_function("x^2")
        func = build_numeric_callable(expr)
        result, error = compute_numerical_integral("Simpson", func, 0.0, 1.0)
        self.assertAlmostEqual(result, 1 / 3, places=10)
        self.assertIsNone(error)

    def test_constant_function_broadcasts_for_arrays(self):
        expr = evaluate_symbolic_function("5")
        func = build_numeric_callable(expr)
        result, _ = compute_numerical_integral("Trapezoidal", func, 0.0, 2.0)
        self.assertAlmostEqual(result, 10.0, places=8)


if __name__ == "__main__":
    unittest.main()
