"""Integrating over a letter other than x."""

import unittest

import calculation
from variable_names import present, swap_latex, swap_math, swap_prose, variable_from


class VariableTests(unittest.TestCase):
    def test_which_letters_can_follow_d(self):
        for text, name in (("", "x"), ("t", "t"), (" y ", "y"), ("theta", "theta"), ("θ", "theta")):
            with self.subTest(text=text):
                self.assertEqual(variable_from(text), name)
        for text in ("e", "i", "d", "2", "xy", "pi", "sin", "t^2"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                variable_from(text)

    def test_calculator_text_changes_places(self):
        for text, variable, expected in (
            ("t^2", "t", "x^2"),
            ("x*t^2", "t", "t*x^2"),
            ("xt", "t", "tx"),
            ("exp(t)*max(t,1)", "t", "exp(x)*max(x,1)"),
            ("sin(theta)", "theta", "sin(x)"),
            ("x*theta", "theta", "theta*x"),
            ("a*sin(x)", "x", "a*sin(x)"),
            ("sint", "t", "sint"),
        ):
            with self.subTest(text=text):
                self.assertEqual(swap_math(text, variable), expected)
                self.assertEqual(
                    swap_math(swap_math(text, variable), variable).replace("*", ""),
                    text.replace("*", ""),
                )
        self.assertEqual(swap_math("rate*t", "t", names=("rate",)), "rate*x")

    def test_latex_and_sentences(self):
        self.assertEqual(
            swap_latex(r"\int \exp{\left(x \right)}\, dx", "t"),
            r"\int \exp{\left(t \right)}\, dt",
        )
        self.assertEqual(swap_latex(r"\frac{x^{2}}{2}", "theta"), r"\frac{\theta ^{2}}{2}")
        self.assertEqual(
            swap_latex(r"u = x^{2},\ du = 2 x\, dx", "u"), r"x = u^{2},\ dx = 2 u\, du"
        )
        self.assertEqual(swap_latex(r"\text{for } x > 0", "t"), r"\text{for } t > 0")
        self.assertEqual(swap_prose("Pole at x = 0: 1/|x − c|", "t"), "Pole at t = 0: 1/|t − c|")
        self.assertEqual(swap_prose("Take a number near x.", "a"), "Take a number near a.")
        self.assertEqual(swap_prose("FriCAS's answer in x", "s"), "FriCAS's answer in s")

    def test_a_model_keeps_its_keys(self):
        model = {"exact": {"latex": "x"}, "steps": [{"key": "x", "why": "x is free"}], "n": 1}
        self.assertEqual(
            present(model, "t"),
            {"exact": {"latex": "t"}, "steps": [{"key": "x", "why": "t is free"}], "n": 1},
        )

    def test_the_other_letters_are_constants(self):
        context = calculation.read_context(swap_math("x*t^2", "t"), swap_math("x=3", "t"), "0", "1")
        result = calculation.auto_result(
            calculation.choose_path("Auto", context), context, timeout=None
        )
        self.assertEqual(result["raw_result"], "1")


if __name__ == "__main__":
    unittest.main()
