"""Reading a function must keep its values, stay quick and give text that reads back."""

import math
import time
import unittest

import calculation
from numeric_methods import build_numeric_callable
from parser_utils import evaluate_symbolic_function


def read(function, lower="-3", upper="2", parameters=""):
    return calculation.read_context(function, parameters, lower, upper)["resolved_func"]


class InputReadingTests(unittest.TestCase):
    def test_values_are_kept_where_the_base_is_negative(self):
        cases = {
            "1/sqrt(abs(x-1))": lambda x: 1 / math.sqrt(abs(x - 1)),
            "cos(x)/sqrt(abs(x))": lambda x: math.cos(x) / math.sqrt(abs(x)),
            "abs(x)^(-1/4)": lambda x: abs(x) ** -0.25,
            "sin(x)/sqrt(abs(2*x+1))": lambda x: math.sin(x) / math.sqrt(abs(2 * x + 1)),
            "exp(-abs(x))/sqrt(abs(x))": lambda x: math.exp(-abs(x)) / math.sqrt(abs(x)),
        }
        for text, expected in cases.items():
            function = build_numeric_callable(evaluate_symbolic_function(read(text)))
            for point in (-2.7, -0.98, -0.3, 0.4, 1.7):
                with self.subTest(text=text, point=point):
                    self.assertAlmostEqual(float(function(point)), expected(point), places=10)

    def test_products_with_sign_read_back(self):
        for text in ("atan(x-1)*sign(x)", "(x+1/2)^2*sign(sin(x))", "atan(x)*sign(x^2-x)"):
            with self.subTest(text=text):
                evaluate_symbolic_function(read(text))

    def test_high_frequency_squares_are_read_at_once(self):
        # simplify() needed more than 25 s here, in the window's own thread.
        for text in ("sin(64*x)^2", "sin(64*pi*x)^2", "sin(a*x)^2"):
            with self.subTest(text=text):
                started = time.perf_counter()
                read(text, "0", "1", "a=128" if "a*" in text else "")
                self.assertLess(time.perf_counter() - started, 1.0)

    def test_common_factors_still_cancel(self):
        self.assertEqual(read("(x^2-1)/(x-1)"), "x + 1")


if __name__ == "__main__":
    unittest.main()
