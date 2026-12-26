"""What each kind of line is read as, and the JavaScript it becomes."""

import json
import math
import subprocess
import unittest
from pathlib import Path

from line_reader import read_lines

ROOT = Path(__file__).resolve().parents[2]


def read(*texts):
    return read_lines([{"id": i, "latex": text, "ascii": text} for i, text in enumerate(texts, 1)])


def one(text, *others):
    return read(text, *others)[0]


def run_js(cases):
    """[(js, x, {name: value})] -> values, with the page's own special functions."""
    script = f"""
      import * as S from {json.dumps((ROOT / "web/js/special.js").as_uri())};
      const cases = {json.dumps(cases)};
      const out = cases.map(([js, x, U]) => new Function("S", "U", "x", "return " + js)(S, U, x));
      console.log(JSON.stringify(out.map((v) => Number.isFinite(v) ? v : String(v))));
    """
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


class SlopeTests(unittest.TestCase):
    """dy/dx = ..., drawn as a slope field."""

    def line(self, latex, text, *others):
        items = [{"id": 1, "latex": latex, "ascii": text}]
        items += [{"id": i, "latex": other, "ascii": other} for i, other in enumerate(others, 2)]
        return read_lines(items)[0]

    def test_the_ways_to_write_it(self):
        for latex, text in (
            (r"\frac{dy}{dx}=x-y", "(dy)/(dx)=x-y"),
            (r"\frac{dy}{dx}==x-y", "(dy)/(dx)==x-y"),
            (r"\frac{\differentialD y}{\differentialD x}=x-y", "(d y)/(d x)=x-y"),
            (r"\frac{\left(\differentialD y\right)}{\left(\differentialD x\right)}=x-y", "((d y))/((d x))=x-y"),
            (r"y^{\prime}=x-y", "y^\u2032=x-y"),
            ("y'=x-y", "y'=x-y"),
        ):
            with self.subTest(latex):
                found = self.line(latex, text)
                self.assertEqual(found["kind"], "slopes", found)
                self.assertNotIn("sides", found)
                self.assertIn("y", found["js"])

    def test_values_and_functions_of_other_lines(self):
        found = self.line(r"\frac{dy}{dx}=a y+f(x)", "(dy)/(dx)=a y+f(x)", "a=2", "f(x)=x^2")
        self.assertEqual((found["kind"], found["uses"]), ("slopes", ["a", "f"]))
        missing = self.line(r"\frac{dy}{dx}=k y", "(dy)/(dx)=k y")
        self.assertEqual((missing["kind"], missing["missing"]), ("error", ["k"]))

    def test_what_is_not_finished_or_wrong(self):
        self.assertEqual(self.line(r"\frac{dy}{dx}", "(dy)/(dx)")["kind"], "incomplete")
        self.assertEqual(self.line(r"\frac{dy}{dx}=", "(dy)/(dx)=")["kind"], "incomplete")
        self.assertEqual(self.line(r"\frac{dy}{dx}=x+", "(dy)/(dx)=x+")["kind"], "incomplete")
        twice = self.line(r"\frac{dy}{dx}=x=y", "(dy)/(dx)=x=y")
        self.assertEqual(twice["message"], "Use only one = in a line.")
        inside = self.line(r"\frac{dy}{dx}=\frac{dy}{dx}", "(dy)/(dx)=(dy)/(dx)")
        self.assertEqual(inside["message"], "Derivatives cannot be read yet.")


class KindTests(unittest.TestCase):
    def test_kinds(self):
        for text, kind in {
            "": "empty",
            "x^2": "curve",
            "y=x^2": "curve",
            "x^2=y": "curve",
            "y=3": "curve",
            "f(x)=sin (x)": "function",
            "g(t)=t^2": "function",
            "a=2": "value",
            "2/3+sqrt(2)": "value",
            "x^2+y^2=1": "equation",
            "x=3": "equation",
            "y=x y+1": "equation",
            "sin(x)=2": "equation",
            "2=x": "equation",
            "x+": "incomplete",
            "y=": "incomplete",
            "sin(": "incomplete",
            "|x": "incomplete",
        }.items():
            with self.subTest(text):
                self.assertEqual(one(text)["kind"], kind)

    def test_integral_and_boxes_are_known_from_the_latex(self):
        lines = [
            {"id": 1, "latex": r"\int_0^1x^2\,dx", "ascii": " int _0^1x^2 d x"},
            {"id": 2, "latex": r"\frac{x}{\placeholder{}}", "ascii": "(x)/()"},
        ]
        self.assertEqual([r["kind"] for r in read_lines(lines)], ["integral", "incomplete"])

    def test_messages(self):
        for text, message in {
            "y=a x": "a has no value yet. Add a line such as a = 2.",
            "x^2+y^2=r^2": "r has no value yet. Add a line such as r = 2.",
            "b=a y^2": "a and b have no value yet. Add a line such as a = 2.",
            "0.1.2": "0.1.2 is not a number.",
            "y=2..5": "2..5 is not a number.",
            "(1,2)": "Points and lists cannot be drawn yet.",
            "x=1,2": "Points and lists cannot be drawn yet.",
            "2=3": "An equation needs x or y.",
            "(1)/(x=2)": "The = is inside a bracket, a fraction or a root. Move out of it first.",
            "x+y": "y can only be used in an equation.",
            "a=x^2": "Write a(x) = … to define a function.",
            "e=2": "e cannot be used as a name.",
            "f(x)=t": "t has no value yet. Add a line such as t = 2.",
            "f(t)=x": "The variable of f is t, not x.",
            "y=x=2": "Use only one = in a line.",
            "f(x,t)=x": "Functions of one variable only, such as f(x).",
            "x<=2": "Inequalities cannot be drawn yet.",
            "sin -x": "Write sin with brackets, such as sin(x).",
            "ln ^(-1)(x)": "Write ln with brackets, such as ln(x).",
            "y=f^2(x)": "f has no value yet. Add a line such as f = 2.",
        }.items():
            with self.subTest(text):
                result = one(text)
                self.assertEqual((result["kind"], result["message"]), ("error", message))

    def test_messages_that_need_the_latex(self):
        for latex, message in {
            r"\sin\frac{1}{2}x": "Write sin with brackets, such as sin(x).",
            r"\frac{d}{dx}x^2": "Derivatives cannot be read yet.",
            r"\frac{d}{\differentialD x}x^2": "Derivatives cannot be read yet.",
            r"\frac{dP}{dx}=x": "Derivatives cannot be read yet.",
            r"x!": "Write gamma(x+1) for x!.",
            r"x\%2": "Write mod(x, 2) for the remainder, or /100 for percent.",
            r"f'\left(x\right)": "Derivatives cannot be read yet.",
            r"\sum_{n=1}^{3}n": "Sums, products and limits cannot be read yet.",
            r"2\int_0^1x\,dx": "An integral needs a line of its own.",
        }.items():
            with self.subTest(latex):
                result = read_lines([{"id": 1, "latex": latex, "ascii": "x"}])[0]
                self.assertEqual(result.get("message"), message)

    def test_a_power_of_a_function_name(self):
        self.assertEqual(
            one("y=f^2(x)", "f(x)=x")["message"],
            "f is a function. Write it with brackets, such as f(x).",
        )


class DefinitionTests(unittest.TestCase):
    def test_a_bare_number_needs_no_answer(self):
        plain = [line.get("plain") for line in read("a=2", "b=-2.5", "c=2pi", "3")]
        self.assertEqual(plain, [True, True, False, True])

    def test_a_named_number_has_a_slider(self):
        lines = read("a=2", "b=-2.5", "c=2pi", "3", "d=3-2", "k=2a")
        self.assertEqual(
            [line.get("slider") for line in lines], [True, True, False, False, False, False]
        )

    def test_letters_without_a_value_are_named(self):
        lines = read("y=a x+b", "x^2=c y", "y=q(x)+d", "d=2")
        self.assertEqual([line.get("missing") for line in lines[:3]], [["a", "b"], ["c"], ["q"]])

    def test_decimals_reach_the_engine_as_fractions(self):
        text = r"\int_0^{1.25}2.50x^{1.5}\,dx"
        ascii_text = "int _0^(1.25)2.50x^(1.5) d x"
        line = read_lines([{"id": 1, "latex": text, "ascii": ascii_text}])[0]
        self.assertEqual(
            line["request"],
            {"function": "(5/2)*x^((3/2))", "lower": "0", "upper": "(5/4)", "variable": "x"},
        )

    def test_order_does_not_matter(self):
        curve, function, value = read("y=a f(x)", "f(x)=x^2", "a=2")
        self.assertEqual(
            (curve["kind"], function["kind"], value["kind"]), ("curve", "function", "value")
        )
        self.assertEqual(curve["uses"], ["a", "f"])

    def test_letters_next_to_brackets(self):
        # f is a function, a is a number, and xf(x) is x times f(x).
        curve, *_ = read("y=a(x+1)+xf(x)", "f(x)=x", "a=2")
        self.assertEqual(curve["kind"], "curve")
        self.assertIn("U.f(x)", curve["js"])
        self.assertNotIn("U.a(", curve["js"])

    def test_names_with_an_index_and_greek_names(self):
        curve, *_ = read("y=a_1x+alpha+x a_(12)", "a_1=2", "alpha=3", "a_(12)=1")
        self.assertEqual((curve["kind"], curve["uses"]), ("curve", ["a_1", "a_12", "alpha"]))

    def test_twice_defined(self):
        first, second = read("a=2", "a=3")
        self.assertEqual(first["kind"], "value")
        self.assertEqual(second["message"], "a is already defined in line 1.")

    def test_circles(self):
        for lines in (("a=b", "b=a"), ("f(x)=f(x-1)",), ("f(x)=g(x)", "g(x)=2f(x)")):
            with self.subTest(lines):
                name = lines[0][0]
                self.assertEqual(one(*lines)["message"], f"{name} is defined through itself.")

    def test_a_function_needs_its_brackets(self):
        self.assertEqual(
            one("y=f+1", "f(x)=x")["message"],
            "f is a function. Write it with brackets, such as f(x).",
        )

    def test_a_line_that_uses_a_bad_line_says_so(self):
        self.assertEqual(one("y=f(x)", "f(x)=q x")["message"], "f has an error in line 2.")


class ConstantTests(unittest.TestCase):
    """x and y in an integral over another letter."""

    def read(self, constants, body="t x", variable="t"):
        latex, text = rf"\int_0^1{body}\,d{variable}", f"int _0^1{body} d {variable}"
        return read_lines([{"id": 3, "latex": latex, "ascii": text, "constants": constants}])

    def test_a_constant_needs_a_value(self):
        line = self.read({})[0]
        self.assertEqual((line["kind"], line["missing"]), ("error", ["x"]))

    def test_its_value_reaches_the_engine_and_has_a_slider(self):
        line, constant = self.read({"x": "-2.5", "y": "7"})
        self.assertEqual(line["request"]["function"], "t*(-(5/2))")
        self.assertEqual((constant["id"], constant["slider"]), ("3:x", True))
        self.assertIn(constant["name"], line["uses"])
        # Over x itself, the value is not used.
        self.assertEqual(len(self.read({"x": "2"}, "x", "x")), 1)

    def test_functions_in_pieces(self):
        text = "Piecewise((x,x<1),(1,True))"
        line = read_lines([{"id": 1, "latex": text, "ascii": text}])[0]
        self.assertEqual(run_js([[line["js"], x, {}] for x in (0.5, 3)]), [0.5, 1])
        spaced = "int  _0^2P i e c e w i s e ((x,x<=1),(1,T r u e )) d x"
        line = read_lines([{"id": 1, "latex": "\\int_0^2" + text, "ascii": spaced}])[0]
        self.assertEqual(line["request"]["function"], "Piecewise((x,x<=1),(1,True))")
        self.assertEqual(one("x<1")["message"], "Inequalities cannot be drawn yet.")


class ValueTests(unittest.TestCase):
    """The JavaScript gives the values that the formula means."""

    X = 1.4
    CASES = {
        "x^2 sin (x)": X**2 * math.sin(X),
        "sec(x)+csc(x)+cot(x)": 1 / math.cos(X) + 1 / math.sin(X) + 1 / math.tan(X),
        "asin(x/2)+acos(x/2)+atan(x)": math.pi / 2 + math.atan(X),
        "asec(x)+acsc(x)+acot(x)": math.pi / 2 + math.atan(1 / X),
        "sinh(x)+cosh(x)": math.exp(X),
        "tanh(x) coth(x)+sech(x) cosh(x)+csch(x) sinh(x)": 3,
        "asinh(x)+acosh(x)": math.asinh(X) + math.acosh(X),
        "atanh(x/2)+acoth(x)": math.atanh(X / 2) + math.atanh(1 / X),
        "ln(x)+log10(x)+log _2(x)": math.log(X) * (1 + 1 / math.log(10) + 1 / math.log(2)),
        "e^x+exp(-x)": math.exp(X) + math.exp(-X),
        "|x-3|+sign(-x)": 0.6,
        "floor(x)+ceil(x)+mod(x+3,2)": 3.4,
        "min(x,1)+max(x,2)": 3,
        "root(3)(x)": X ** (1 / 3),
        "gamma(x)": math.gamma(X),
        "erf(x)+erfc(x)": 1,
        "erf(x)": math.erf(X),
        "zeta(x)": 3.105547,
        "2pi x": 2 * math.pi * X,
        "x^x": X**X,
        "xsin(x)": X * math.sin(X),
        "3x/4/2": 3 * X / 8,
        "-x^2": -(X**2),
        "2^3^2": 512,
        "1-2-3x": -1 - 3 * X,
        # As the editor writes them.
        "sin ^2(x)": math.sin(X) ** 2,
        "sin (x)^2": math.sin(X) ** 2,
        "sin ^(-1)(x/2)": math.asin(X / 2),
        "x sin x cos x": X * math.sin(X) * math.cos(X),
        "sin 2x": math.sin(2 * X),
        "sin x^2+1": math.sin(X**2) + 1,
        "sin x/2": math.sin(X) / 2,
        "sin ^2 x": math.sin(X) ** 2,
        "ln sqrt(x)": math.log(X) / 2,
        "cos |x-3|": math.cos(X - 3),
        "2 sin x": 2 * math.sin(X),
        "⌊x⌋+⌈x⌉": 3,
        "Gamma(x)": math.gamma(X),
        "f l o o r (x)": 1,
        "1.5x": 1.5 * X,
        "x^(10)": X**10,
        "(x+1)(x-1)": X**2 - 1,
        "x(x+1)": X * (X + 1),
        "2^x": 2**X,
        "1/2x": X / 2,
        "x^2/2x": X**3 / 2,
    }

    def test_values(self):
        results = [one(text) for text in self.CASES]
        self.assertEqual({r["kind"] for r in results}, {"curve", "value"}, results)
        values = run_js([[r["js"], self.X, {}] for r in results])
        for (text, expected), value in zip(self.CASES.items(), values, strict=True):
            with self.subTest(text):
                self.assertAlmostEqual(value, expected, places=6)

    def test_equations_are_the_difference_of_their_sides(self):
        lines = read("x^2+y^2=r^2", "r=5", "f(t)=t^2", "x y+e^y=f(y)")
        script = f"""
          import * as S from {json.dumps((ROOT / "web/js/special.js").as_uri())};
          const U = {{r: 5, f: (t) => t * t}};
          const at = (js, x, y) => new Function("S", "U", "x", "y", "return " + js)(S, U, x, y);
          const [circle, other] = {json.dumps([lines[0]["js"], lines[3]["js"]])};
          console.log(JSON.stringify([at(circle, 3, 4), at(circle, 6, 0), at(other, 2, 1)]));
        """
        done = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=True,
        )
        for value, expected in zip(json.loads(done.stdout), [0, 11, 1 + math.e], strict=True):
            self.assertAlmostEqual(value, expected)

    def test_nothing_is_simplified_away(self):
        texts = ["sqrt(x)^2", "x/x", "ln(x)-ln(x)", "(x^2-1)/(x-1)", "0/x"]
        at = [-1, 0, -1, 1, 0]
        values = run_js([[one(t)["js"], x, {}] for t, x in zip(texts, at, strict=True)])
        self.assertEqual(values, ["NaN"] * 5)

    def test_large_powers_do_not_overflow(self):
        cases = {
            ("x^1010/(1+x)^2022", 2.0): math.exp(1010 * math.log(2) - 2022 * math.log(3)),
            ("x^1010/(1+x)^2022", 2.295): math.exp(1010 * math.log(2.295) - 2022 * math.log(3.295)),
            ("x^201/(1+x^2)^200", -100.0): -math.exp(201 * math.log(100) - 200 * math.log(10001)),
            ("3x^80", 1.5): 3 * 1.5**80,
            ("x^100/x^100", 0.0): "NaN",
            ("e^x/(e^x+1)", 5000.0): 1,
            ("e^x/(e^x+1)", -5000.0): 0,
            ("(e^x-e^(-x))/(e^x+e^(-x))", -900.0): -1,
            ("(1+2x^2022)/(x+x^2023)", -2.0): -1,
            ("(1+2x^2022)/(x+x^2023)", 0.0): "NaN",
            ("1/(x^2024-x^4047)", 2.0): 0,
            ("x^x/(x^x+1)", 400.0): 1,
            ("e^x sqrt(-x)", 1.0): "NaN",
            ("e^(-x)/x", 0.0): "NaN",
        }
        values = run_js([[one(text)["js"], x, {}] for text, x in cases])
        for (case, expected), value in zip(cases.items(), values, strict=True):
            with self.subTest(case):
                if isinstance(expected, str):
                    self.assertEqual(value, expected)
                else:
                    self.assertAlmostEqual(value, expected, delta=abs(expected) * 1e-9 + 1e-300)

    def test_real_odd_roots_of_negative_numbers(self):
        texts = ["root(3)(x)", "x^(1/3)", "x^(2/3)", "x^(-1/3)", "x^(1/2)", "x^(3/2)"]
        values = run_js([[one(t)["js"], -8, {}] for t in texts])
        for value, expected in zip(values[:4], [-2, -2, 4, -0.5], strict=True):
            self.assertAlmostEqual(value, expected)
        self.assertEqual(values[4:], ["NaN", "NaN"])


if __name__ == "__main__":
    unittest.main()
