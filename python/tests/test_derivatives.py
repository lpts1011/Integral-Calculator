"""d/dx (...) and f'(x) in the lines of the sheet."""

import math
import random
import unittest

from line_reader import read_lines
from test_line_reader import run_js

D = "(d)/(d x)"
PRIME = "\u2032"


def read(*texts):
    return read_lines([{"id": i, "latex": text, "ascii": text} for i, text in enumerate(texts, 1)])


class ReadingTests(unittest.TestCase):
    def values(self, line, points, **letters):
        self.assertIn("js", line, line)
        return run_js([(line["js"], x, letters) for x in points])

    def test_the_ways_to_write_it(self):
        for text, at_two in {
            f"y={D}(2x)": 2,
            f"{D}(x^3)": 12,
            f"y={D}x^3": 12,
            f"y={D}x^3+x": 14,
            f"y={D}-x^3": -12,
            f"y=1+{D}x^2 x": 13,
            f"y={D}(x)(x+1)": 5,
            f"y={D}(x+1)^2": 6,
            f"y=3{D}x^2": 12,
            "y=(2d)/(d x)x^2": 8,
            "y=(d(x^3))/(d x)": 12,
            "y=(d^2)/(d x^2)x^3": 12,
            "y=(d^(3))/(d x^(3))x^3": 6,
            f"y={D}{D}x^3": 12,
            f"y=({D}x^3)/x": 6,
            f"y={D}sqrt(2x)": 0.5,
            f"y={D}ln x": 0.5,
        }.items():
            with self.subTest(text):
                line = read(text)[0]
                self.assertEqual(line["kind"], "curve", line)
                self.assertAlmostEqual(self.values(line, [2])[0], at_two, places=12)

    def test_functions_of_other_lines(self):
        f = "f(x)=x^3"
        for text, at_two in {
            f"y=f{PRIME}(x)": 12,
            "y=f^'(x)": 12,
            f"y=f^({PRIME}{PRIME})(x)": 12,
            "y=f^\u2033(x)": 12,
            f"y=f{PRIME}(2x)": 48,
            f"y=x f{PRIME}(x)^2": 288,
            f"y={D}f(2x)": 96,
            f"y={D}f{PRIME}(x)": 12,
            "y=(d f)/(d x)": 12,
            f"y=f(f{PRIME}(x)/12)": 1,
        }.items():
            with self.subTest(text):
                line = read(text, f)[0]
                self.assertIn("js", line, line)
                script = line["js"].replace("U.f(", "((t) => t**3)(")
                self.assertAlmostEqual(run_js([(script, 2, {})])[0], at_two, places=12)

    def test_values_keep_their_sliders(self):
        line = read(f"y=f{PRIME}(x)", "f(t)=a t^2", "a=3")[0]
        self.assertIn("f", line["uses"])
        script = line["js"].replace("U.f(", "((t) => U.a*t*t)(")
        self.assertEqual(run_js([(script, 2, {"a": 3}), (script, 2, {"a": 5})]), [12, 20])

    def test_kinds(self):
        f = "f(x)=x^2"
        self.assertEqual(read(f"f{PRIME}(3)", f)[0]["kind"], "value")
        self.assertEqual(read(f"b=f{PRIME}(3)", f)[0]["name"], "b")
        self.assertEqual(read(f"g(x)=f{PRIME}(x)", f)[0]["kind"], "function")
        self.assertEqual(read(f"x^2+y^2=f{PRIME}(x)", f)[0]["kind"], "equation")
        self.assertEqual(read("y=(d)/(d x)")[0]["kind"], "incomplete")
        partial = read(f"{D}(x^2 y)=4")[0]
        self.assertEqual(partial["kind"], "equation")

    def test_the_formula_under_the_line(self):
        for text, latex in {
            f"y={D}(2x)": "2",
            f"y={D}x^2+1": "2 x + 1",
            f"y={D}(1.5x^2)": "3 x",
            f"y={D}ln(x)": r"\frac{1}{x}",
            f"y={D}ln(abs(x))": r"\frac{1}{x}",
            f"y={D}x^x": r"x^{x} \left(\ln{\left(x \right)} + 1\right)",
            f"y={D}tan(x)": r"\sec^{2}{\left(x \right)}",
        }.items():
            with self.subTest(text):
                self.assertEqual(read(text)[0]["derived"], latex)
        self.assertEqual(read(f"f{PRIME}(3)", "f(x)=a x^2", "a=2")[0]["derived"], "6 a")
        root = read(f"f{PRIME}(sqrt(2))", "f(x)=(x^2+1)/(x-1)")[0]["derived"]
        self.assertIn(root, {r"- 4 \sqrt{2} - 5", r"-5 - 4 \sqrt{2}"})
        self.assertNotIn("derived", read("y=x^2")[0])

    def test_text_for_the_engine(self):
        line = {"id": 1, "latex": r"\int f'(x)dx", "ascii": f"int  _0^1f^{PRIME}(x)d x"}
        others = [{"id": i, "latex": t, "ascii": t} for i, t in enumerate(("f(t)=a t^2", "a=3"), 2)]
        found = read_lines([line, *others])[0]
        self.assertEqual(found["kind"], "integral", found)
        value = eval(found["request"]["function"].replace("^", "**"), {"x": 2})
        self.assertEqual(value, 12)
        self.assertEqual(eval(read(f"y={D}(x^2)")[0]["sides"][0].replace("^", "**"), {"x": 5}), 10)
        # x is a constant of an integral over t.
        line = {
            "id": 1,
            "latex": r"\int",
            "ascii": f"int  _0^1{D}(x^2 t)d t",
            "constants": {"x": "3"},
        }
        found = read_lines([line])[0]
        self.assertEqual(found["kind"], "integral", found)
        self.assertEqual(eval(found["request"]["function"].replace("^", "**"), {"t": 2}), 12)

    def test_the_editor_loses_a_prime(self):
        """f''(x) as LaTeX comes with one prime less in the text beside it."""
        other = {"id": 2, "latex": "f(x)=x^4", "ascii": "f(x)=x^4"}
        for latex, text, derived in (
            (r"f''\left(x\right)", f"f^{PRIME}(x)", "12 x^{2}"),
            (r"f'''\left(x\right)", f"f^({PRIME}{PRIME})(x)", "24 x"),
            (r"f^{''}(x)", f"f^(^{PRIME})(x)", "12 x^{2}"),
            (r"f^{\doubleprime}(x)", "f^\u2033(x)", "12 x^{2}"),
            (r"f^{\prime\prime\prime}(x)", f"f^({PRIME}{PRIME}{PRIME})(x)", "24 x"),
            (r"f'(x)+f''(x)", f"f^{PRIME}(x)+f^{PRIME}(x)", r"4 x^{2} \left(x + 3\right)"),
        ):
            with self.subTest(latex):
                line = read_lines([{"id": 1, "latex": latex, "ascii": text}, other])[0]
                self.assertEqual(line.get("derived"), derived, line)

    def test_a_letter_that_other_lines_use(self):
        """d/da of what depends on a by way of other lines."""
        others = ("a=3", "b=a^2", "f(x)=a x+b")
        for text, latex, at_two in (
            ("y=(d)/(d a)(a x)", "x", 2),
            ("y=(d)/(d a)f(x)", "2 a + x", 8),
            ("y=(d)/(d a)(b x)", "2 a x", 12),
            ("y=(d)/(d x)(b x)", "b", 9),
        ):
            with self.subTest(text):
                line = read(text, *others)[0]
                self.assertEqual(line["derived"], latex)
                script = line["js"].replace("U.f(", "((t) => 3*t+9)(")
                self.assertEqual(run_js([(script, 2, {"a": 3, "b": 9})])[0], at_two)
                self.assertEqual(eval(line["sides"][0].replace("^", "**"), {"x": 2}), at_two)

    def test_messages(self):
        for texts, message in {
            (f"y=f{PRIME}(x)",): "f is not a function yet. Add a line such as f(x) = x^2.",
            (f"y=f{PRIME}(x)", "f=2"): "f is not a function yet. Add a line such as f(x) = x^2.",
            (f"y=f{PRIME}+1", "f(x)=x"): "Write f'(x) with brackets.",
            (f"sin{PRIME}(x)",): "Write a derivative of sin as d/dx (sin(x)).",
            ("y=(d P)/(d x)",): "P is not a function yet. Add a line such as P(x) = x^2.",
            (f"y{PRIME}+y=x",): "For a slope field, write dy/dx = and then the rest.",
            ("(d y)/(d x)+y=x",): "For a slope field, write dy/dx = and then the rest.",
            ("y=(d^2)/(d x)x^3",): "Write the same order above and below, as in d^2/dx^2.",
            (
                "y=(d)/(d x(2x))",
            ): "Move out of the fraction with the right arrow key, then write what to differentiate.",
            (f"y={D}gamma(x)",): "The derivative of gamma cannot be drawn.",
            (f"f(x)={D}f(x)",): "f is defined through itself.",
            ("y=(d)/(d t)t^2",): "t has no value yet. Add a line such as t = 2.",
        }.items():
            with self.subTest(texts):
                self.assertEqual(read(*texts)[0].get("message"), message)

    def test_an_error_reaches_the_lines_that_use_it(self):
        lines = read("y=g(x)", f"g(x)={D}gamma(x)", "y=x")
        self.assertEqual(lines[0]["message"], "g has an error in line 2.")
        self.assertEqual(lines[2]["kind"], "curve")

    def test_a_slope_field_may_use_it(self):
        items = [
            {"id": 1, "latex": r"\frac{dy}{dx}=f'(x)y", "ascii": f"(d y)/(d x)=f^{PRIME}(x)y"},
            {"id": 2, "latex": "f(x)=x^2", "ascii": "f(x)=x^2"},
        ]
        self.assertEqual(read_lines(items)[0]["kind"], "slopes")
        also = {"id": 1, "latex": r"\frac{d}{dx}y=x", "ascii": f"{D}y=x"}
        self.assertEqual(read_lines([also])[0]["kind"], "slopes")


class ValueTests(unittest.TestCase):
    def test_where_there_is_no_slope(self):
        cases = {
            "abs(x)": {0: None, 2: 1, -2: -1},
            "x abs(x)": {0: 0, 3: 6},
            "sign(x)": {0: None, 1: 0},
            "floor(x)": {1: None, 1.5: 0},
            "max(x, 1)": {1: None, 0: 0, 2: 1},
            "max(x^2, 0)": {0: 0, 3: 6},
            "Piecewise((x^2, x<1), (2x-1, True))": {1: 2, 0: 0, 5: 2},
            "Piecewise((x^2, x<1), (x+3, True))": {1: None, 0: 0, 5: 1},
            "abs(sin(x))": {math.pi: None, 1: math.cos(1)},
            "ln(x)": {-1: None, 2: 0.5},
            "ln(abs(x))": {-2: -0.5, 4: 0.25},
            "x^x": {1: 1, 2: 4 * (math.log(2) + 1)},
            "sqrt(x)^2": {-1: None, 4: 1},
            "sqrt(x)": {0: None, 4: 0.25},
            "root(3)(x)": {-8: 1 / 12},
            "mod(x, 2)": {2: None, 3: 1},
            "e^x/(e^x+1)": {800: 0, 0: 0.25},
        }
        for text, wanted in cases.items():
            line = read(f"y={D}({text})")[0]
            self.assertIn("js", line, (text, line))
            found = run_js([(line["js"], x, {}) for x in wanted])
            for x, value in zip(wanted, found, strict=True):
                with self.subTest(text, x=x):
                    if wanted[x] is None:
                        self.assertIsInstance(value, str)
                    else:
                        self.assertAlmostEqual(value, wanted[x], places=10)

    def test_second_derivatives_at_corners(self):
        line = read("y=(d^2)/(d x^2)(x abs(x))")[0]
        self.assertEqual(run_js([(line["js"], x, {}) for x in (0, 1, -1)]), ["NaN", 2, -2])

    def test_against_differences(self):
        """Random formulas: the slope is what the function itself shows."""
        parts = [
            "x",
            "sin(x)",
            "cos(2x)",
            "e^x",
            "ln(x^2+1)",
            "sqrt(x^2+2)",
            "atan(x)",
            "x^3",
            "tanh(x)",
            "abs(x-1)",
            "sec(x/3)",
            "asinh(x)",
            "erf(x)",
            "2^x",
            "1/(x^2+1)",
            "log_3(x^2+2)",
            "root(3)(x)",
            "acot(x+9)",
            "asec(x^2+2)",
            "max(x, 1/3)",
        ]
        generator = random.Random(7)
        texts = [
            f"({a}){sign}({b})"
            for a, b, sign in (
                (generator.choice(parts), generator.choice(parts), generator.choice("+*/-"))
                for _ in range(120)
            )
        ] + parts
        points = [-1.7, 0.6, 2.3]
        step = 1e-5
        cases, wanted = [], []
        for text in texts:
            text = text.replace(")*(", ")(")
            line, slope = read(f"y={text}", f"y={D}({text})")
            for x in points:
                cases += [
                    (line["js"], x - step, {}),
                    (line["js"], x + step, {}),
                    (slope["js"], x, {}),
                ]
                wanted.append((text, x))
        found = run_js(cases)
        checked = 0
        for i, (text, x) in enumerate(wanted):
            before, after, slope = found[3 * i : 3 * i + 3]
            if isinstance(before, str) or isinstance(after, str) or abs(before) > 1e3:
                continue
            with self.subTest(text, x=x):
                self.assertNotIsInstance(slope, str)
                rough = (after - before) / (2 * step)
                self.assertLess(abs(rough - slope), 1e-4 * (1 + abs(slope)))
            checked += 1
        self.assertGreater(checked, 350)


if __name__ == "__main__":
    unittest.main()
