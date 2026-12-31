"""What stands before the decimal of a number on the sheet, in radians and in degrees."""

import time
import unittest

from exact_values import exact_value
from line_reader import read_lines


def shown(*texts, degrees=False):
    lines = [
        {"id": i, "latex": text, "ascii": text, "degrees": degrees} for i, text in enumerate(texts)
    ]
    formula = read_lines(lines)[0].get("formula")
    found = formula and exact_value(formula)
    return found["latex"] if found else None


class ExactValues(unittest.TestCase):
    def test_exact_forms(self):
        for text, latex in {
            "sin(pi/4)": r"\frac{\sqrt{2}}{2}",
            "sin(pi/2)": "1",
            "tan(pi/8)": r"\sqrt{2} - 1",
            "sin(pi/12)": r"\frac{\sqrt{6} - \sqrt{2}}{4}",
            "sin(pi/5)": r"\frac{\sqrt{10 - 2 \sqrt{5}}}{4}",
            "asin(1/2)": r"\frac{\pi}{6}",
            "sqrt(8)": r"2 \sqrt{2}",
            "sqrt(5+2*sqrt(6))": r"\sqrt{2} + \sqrt{3}",
            "1/3+1/4": r"\frac{7}{12}",
            "0.1+0.2": r"\frac{3}{10}",
            "3-2": "1",
            "ln(8)/ln(2)": "3",
            "zeta(2)": r"\frac{\pi^{2}}{6}",
            "sinh(ln(2))": r"\frac{3}{4}",
            "tan(pi/2)": r"\text{undefined}",
            "1/0": r"\text{undefined}",
        }.items():
            self.assertEqual(shown(text), latex, text)

    def test_nothing_that_says_nothing(self):
        for text in ["ln(2)", "sqrt(2)", "sin(pi/7)", "2*pi", "e^2", "sin(1)", "(1+sqrt(5))/2"]:
            self.assertIsNone(shown(text), text)

    def test_other_lines(self):
        self.assertEqual(shown("f(a)", "a=pi/3", "f(x)=cos(x)"), r"\frac{1}{2}")

    def test_degrees(self):
        for text, latex in {
            "sin(30)": r"\frac{1}{2}",
            "sin(45)": r"\frac{\sqrt{2}}{2}",
            "sin^2(60)": r"\frac{3}{4}",
            "asin(1/2)": "30",
            "atan(tan(20))": "20",
            "cos(180)": "-1",
            "tan(90)": r"\text{undefined}",
        }.items():
            self.assertEqual(shown(text, degrees=True), latex, text)
        for text in ["sin(20)", "asin(0.3)", "sinh(1)"]:
            self.assertIsNone(shown(text, degrees=True), text)
        self.assertEqual(shown("f(60)", "f(x)=cos(x)", degrees=True), r"\frac{1}{2}")

    def test_degrees_in_curves_and_integrals(self):
        curve, integral = read_lines(
            [
                {"id": 1, "latex": "y=", "ascii": "y=sin(x)", "degrees": True},
                {
                    "id": 2,
                    "latex": r"\int_0^{90}\sin(x)dx",
                    "ascii": "int _0^(90)sin(x) d x",
                    "degrees": True,
                },
            ]
        )
        self.assertIn("Math.PI", curve["js"])
        self.assertIn("pi/180", integral["request"]["function"])
        self.assertEqual(integral["request"]["upper"], "90")

    def test_answers_in_degrees_are_written_in_degrees(self):
        for text, latex in {
            "2sin(20)cos(20)": r"\sin{\left(40 \right)}",
            "sin(20)/cos(20)": r"\tan{\left(20 \right)}",
        }.items():
            self.assertEqual(shown(text, degrees=True), latex, text)
        lines = [
            {"id": i, "latex": text, "ascii": text, "degrees": True}
            for i, text in enumerate(["y=f'(x)", "f(x)=sin(x)"])
        ]
        self.assertEqual(read_lines(lines)[0]["derived"], r"\frac{\pi \cos{\left(x \right)}}{180}")

    def test_inverse_functions_of_exact_angles(self):
        for text, latex in {
            "arccos(cos(180))": "180",
            "arcsin(sin(90))": "90",
            "arcsin(-sin(90))": "-90",
            "arctan(tan(90))": r"\text{undefined}",
        }.items():
            self.assertEqual(shown(text, degrees=True), latex, text)
        self.assertEqual(shown("arcsin(sin(pi/2))"), r"\frac{\pi}{2}")

    def test_a_greek_letter_before_a_function(self):
        for degrees in (False, True):
            for text in ("gamma arcsin(1)", "gamma sin^2(1)"):
                items = [text, "gamma=3"]
                lines = [
                    {"id": i, "latex": t, "ascii": t, "degrees": degrees}
                    for i, t in enumerate(items)
                ]
                self.assertIn("U.gamma*", read_lines(lines)[0]["js"].replace(" ", ""))

    def test_floor_of_a_fraction(self):
        for text, latex in {
            "ceil(8*8/12)": "6",
            "floor(3+(-8/10))": "2",
            "floor(0/4)": "0",
        }.items():
            self.assertEqual(shown(text), latex, text)
            line = read_lines([{"id": 1, "latex": text, "ascii": text}])[0]
            self.assertRegex(line["js"], "floor|ceil")

    def test_the_decimal_is_called_equal_only_if_it_is(self):
        found = {t: exact_value(t) for t in ["10^15+1", "10^20", "1/4", "1/3", "erf(60)-1"]}
        self.assertFalse(found["10^15+1"]["decimal"])
        self.assertTrue(found["10^20"]["decimal"])
        self.assertTrue(found["1/4"]["decimal"])
        self.assertFalse(found["1/3"]["decimal"])
        self.assertIsNone(found["erf(60)-1"])
        self.assertGreater(exact_value("degrees:10^6*cos(90*pi/180)")["size"], 1e5)

    def test_huge_numbers_take_no_time(self):
        start = time.monotonic()
        for text in [
            "9^(9^9)",
            "gamma(10^8)",
            "exp(10^9)",
            "exp(-10^9)",
            "(1+1/10000)^10000",
            "1.0001^10000",
            "(1+1/1000000)^1000000",
            "(10^(-2000))^(10^6)",
        ]:
            self.assertIsNone(shown(text), text)
        self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
