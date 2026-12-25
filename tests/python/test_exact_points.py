"""Exact coordinates of special points: found, proved and written shortly."""

import math
import unittest

from exact_points import exact_points
from line_reader import read_lines

PHI = (1 + math.sqrt(5)) / 2


def texts(curve, others, points):
    return [
        found and tuple(text for text, *_ in found)
        for found in exact_points(curve, others, points)
    ]


class ExactPointsTests(unittest.TestCase):
    def test_points_of_curves(self):
        root = math.sqrt
        for curve, others, point, expected in (
            (["x^2"], [["8"]], (-root(8), 8), ("−2√2", "8")),
            (["x^2-x-1"], [], (PHI, 0), ("(1 + √5)/2", "0")),
            (["x^2-x-1"], [], (0.5, -1.25), ("1/2", "−5/4")),
            (["sin(x)"], [["1/2"]], (5 * math.pi / 6, 0.5), ("5π/6", "1/2")),
            (["sin(x)"], [["cos(x)"]], (-3 * math.pi / 4, -root(0.5)), ("−3π/4", "−√2/2")),
            (["sin(x)"], [["1/3"]], (math.asin(1 / 3), 1 / 3), ("arcsin(1/3)", "1/3")),
            (["tan(x)"], [["2"]], (math.atan(2), 2), ("arctan(2)", "2")),
            (["exp(x)"], [["5"]], (math.log(5), 5), ("ln(5)", "5")),
            (["2^x"], [["3"]], (math.log2(3), 3), ("ln(3)/ln(2)", "3")),
            (["x*exp(-x)"], [], (1, 1 / math.e), ("1", "1/e")),
            (["x^3"], [["2"]], (2 ** (1 / 3), 2), ("∛2", "2")),
            (["exp(-x^2)"], [["1/2"]], (root(math.log(2)), 0.5), ("√ln(2)", "1/2")),
            (["sqrt(x-1)"], [], (1, 0), ("1", "0")),
            (["abs(x-2)+1"], [], (2, 1), ("2", "1")),
            (["16/5*x^2"], [["1"]], (root(5) / 4, 1), ("√5/4", "1")),
        ):
            with self.subTest(curve=curve, others=others):
                self.assertEqual(texts(curve, others, [point]), [expected])

    def test_points_of_equations(self):
        half = math.sqrt(4.5)
        circle = ["x^2+y^2", "9"]
        self.assertEqual(
            texts(circle, [["x"], ["(x-6)^2+y^2", "9"]], [(half, half), (3, 0), (0, -3)]),
            [("3√2/2", "3√2/2"), ("3", "0"), ("0", "−3")],
        )
        x, y = (math.sqrt(6) + math.sqrt(2)) / 2, (math.sqrt(6) - math.sqrt(2)) / 2
        self.assertEqual(
            texts(["x^2+y^2", "4"], [["x*y", "1"]], [(x, y)]), [("(√2 + √6)/2", "(√6 − √2)/2")]
        )

    def test_no_form_is_better_than_a_wrong_one(self):
        self.assertEqual(texts(["cos(x)"], [["x"]], [(0.7390851332151607,) * 2]), [None])
        # This one once led to a fraction with 30 digits, which took minutes.
        points = [(-3.866398883250696, 0.12539939452908494), (0, 2)]
        self.assertEqual(texts(["2/(1+x^2)"], [["log(x+5)"]], points), [None, ("0", "2")])
        # Near 1/3, but not there.
        almost = "x-1/3-1/10^14"
        self.assertNotEqual(texts([almost], [], [(1 / 3, 0)]), [("1/3", "0")])
        # Not a special point at all, a letter without a value, and no formula.
        self.assertEqual(texts(["x^2"], [], [(1.5, 2.25)]), [None])
        self.assertEqual(texts(["x^2"], [["b*x"], ["("]], [(0, 0)]), [("0", "0")])

    def test_the_numbers_come_with_the_text(self):
        ((across, up),) = exact_points(["x^2"], [["2"]], [(math.sqrt(2), 2)])
        self.assertEqual(across, ["√2", math.sqrt(2), False])
        self.assertEqual(up, ["2", 2.0, True])

    def test_the_reader_gives_curves_without_other_names(self):
        lines = ["a=3.2", "f(x)=a x^2", "y=f(x+1)", "x^2+y^2=a", "g(t)=t+a", "5"]
        found = read_lines(
            [{"id": i, "latex": text, "ascii": text} for i, text in enumerate(lines)]
        )
        self.assertNotIn("sides", found[0])
        self.assertNotIn("sides", found[5])
        self.assertEqual([len(line.get("sides", [])) for line in found], [0, 1, 1, 2, 1, 0])
        self.assertEqual(texts(found[2]["sides"], [], [(-1, 0)]), [("−1", "0")])
        height = 3.2 - 2
        self.assertEqual(texts(found[4]["sides"], [], [(-3.2, 0)]), [("−16/5", "0")])
        self.assertEqual(
            texts(found[3]["sides"], [["y", "6/5"]], [(math.sqrt(3.2 - height**2), height)]),
            [("2√11/5", "6/5")],
        )


if __name__ == "__main__":
    unittest.main()
