"""Integrals: their parts, what other lines put into them, and their messages."""

import unittest

from integral_line import split_integral
from line_reader import read_lines
from web_api import start

from solving import expand
from solving.parsing.solving_parser import parse_expr


def read(*texts):
    """Lines written as the editor writes them; an integral starts with int."""
    return read_lines(
        [
            {"id": i, "latex": (r"\int " if "int" in text else "") + "x", "ascii": text}
            for i, text in enumerate(texts, 1)
        ]
    )


def request(text, *others):
    result = read(text, *others)[0]
    found = result.get("request")
    return tuple(found.values()) if found else result.get("message", result["kind"])


class SplitTests(unittest.TestCase):
    def test_parts(self):
        for text, parts in {
            " int  _0^1x^2 d x": ("0", "1", "x^2", "x"),
            " int  _(-1)^(10)x d x": ("-1", "10", "x", "x"),
            " int  _((1)/(2))^(pi)x d x": ("(1)/(2)", "pi", "x", "x"),
            " int  x e^x d x": ("", "", "x e^x", "x"),
            " int  _(())^(())x d x": ("", "", "x", "x"),
            " int  _(-oo)^(oo)e^(-x^2)d x": ("-oo", "oo", "e^(-x^2)", "x"),
            " int  _0^a sin (t) d t": ("0", "a", "sin (t)", "t"),
            " int  _0^1theta^2 d theta": ("0", "1", "theta^2", "theta"),
        }.items():
            with self.subTest(text):
                self.assertEqual(split_integral(text), parts)


class RequestTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(request(" int  _0^1x^2 d x"), ("x^2", "0", "1", "x"))
        self.assertEqual(request(" int  x e^x d x"), ("x*e^x", "", "", "x"))
        self.assertEqual(request(" int  _0^(oo)e^(-t) d t"), ("e^(-t)", "0", "inf", "t"))
        self.assertEqual(request(" int  sin 2x d x"), ("sin(2*x)", "", "", "x"))

    def test_definitions_are_filled_in(self):
        self.assertEqual(
            request(" int  _0^a f(x) d x", "f(x)=x^2+b", "a=2", "b=3a"),
            ("(x^2+(3*2))", "0", "2", "x"),
        )
        self.assertEqual(
            request(" int  f(2t+1) d t", "f(x)=x g(x)", "g(u)=u^2"),
            ("((2*t+1)*(((2*t+1))^2))", "", "", "t"),
        )

    def test_the_variable_is_not_the_value_of_the_same_name(self):
        # f(t) = a t with a = 2, integrated over its own letter a: 2a.
        self.assertEqual(request(" int  _0^1f(a) d a", "f(t)=a t", "a=2"), ("(2*a)", "0", "1", "a"))
        self.assertEqual(request(" int  _0^1a d a", "a=2"), ("a", "0", "1", "a"))

    def test_messages(self):
        for text, message in {
            " int  _0^1x": "End the integral with dx.",
            " int  _0^1x d x+1": "Nothing can follow dx. Give the integral a line of its own.",
            " int  (d x)/(x)": "End the integral with dx.",
            " int  _0^(())x d x": "Fill in both limits, or leave both blank.",
            " int   int  x d x d y": "Double integrals cannot be read yet.",
            " int  _0^1x d t": "x is a constant here and needs a value. The integral is over t.",
            " int  _0^x x d x": "x cannot be in a limit, because the integral is over x.",
            " int  _0^1b x d x": "b has no value yet. Add a line such as b = 2.",
            " int  _(())^(())() d x": "incomplete",
        }.items():
            with self.subTest(text):
                self.assertEqual(request(text), message)

    def test_a_bad_definition(self):
        self.assertEqual(request(" int  f(x) d x", "f(x)=q x"), "f has an error in line 2.")

    def test_the_graph_gets_the_function_and_the_limits(self):
        result = read(" int  _0^(2pi)a sin (t) d t", "a=2")[0]
        self.assertEqual(result["kind"], "integral")
        self.assertEqual(result["js"], "(U.a*Math.sin(x))")
        self.assertEqual(result["limits"], ["0", "(2*Math.PI)"])
        self.assertEqual(result["uses"], ["a"])
        self.assertIsNone(read(" int  x d x")[0]["limits"])


class AdjustableTests(unittest.TestCase):
    """The integral with its sliders still as letters, for the calculator beside the sheet."""

    def adjustable(self, text, *others, **more):
        items = [{"id": 1, "latex": r"\int x", "ascii": text, **more}]
        items += [{"id": i, "latex": "x", "ascii": other} for i, other in enumerate(others, 2)]
        found = read_lines(items)[0].get("adjustable")
        return found and (*list(found.values())[:4], found["values"])

    def test_sliders_stay_letters(self):
        for texts, found in {
            (" int  _0^a sin (a x) d x", "a=1"): ("sin(a*x)", "0", "a", "x", {"a": "1"}),
            (" int  _0^1 a x d x", "a=-1.5"): ("a*x", "0", "1", "x", {"a": "-1.5"}),
            (" int  _0^1 f(x) d x", "f(t)=a t+b", "a=2", "b=a^2"): (
                "(a*x+(a^2))",
                "0",
                "1",
                "x",
                {"a": "2"},
            ),
            (" int  a theta x d x", "a=2", "theta=3"): (
                "a*theta*x",
                "",
                "",
                "x",
                {"a": "2", "theta": "3"},
            ),
        }.items():
            with self.subTest(texts):
                self.assertEqual(self.adjustable(*texts), found)
        constant = self.adjustable(" int  _0^1 t x d t", constants={"x": "2"})
        self.assertEqual(constant, ("t*x", "0", "1", "t", {"x": "2"}))

    def test_what_has_no_slider_there(self):
        # Without sliders; over the slider's own letter; and with an index, which the
        # calculator cannot read.
        self.assertIsNone(self.adjustable(" int  _0^1 x^2 d x"))
        self.assertIsNone(self.adjustable(" int  _0^1 a d a", "a=2"))
        self.assertIsNone(self.adjustable(" int  _0^1 f(a) d a", "f(t)=a t", "a=2"))
        self.assertIsNone(self.adjustable(" int  _0^1 a_1 x d x", "a_1=2"))
        self.assertIsNone(self.adjustable(" int  _0^1 b x d x", "b=1/2"))

    def test_the_same_integral(self):
        """The engine gives the same function for both."""
        for texts in (
            (" int  _0^a f(x) d x", "f(u)=b u^2", "a=2", "b=3"),
            (" int  _0^1 a^2 theta t d t", "a=1.5", "theta=-2"),
        ):
            with self.subTest(texts):
                items = [
                    {"id": i, "latex": (r"\int " if i == 1 else "") + "x", "ascii": text}
                    for i, text in enumerate(texts, 1)
                ]
                line = read_lines(items)[0]
                wanted = line["adjustable"]
                parameters = ", ".join(f"{n}={v}" for n, v in wanted["values"].items())
                both = [start({**wanted, "parameters": parameters}), start(line["request"])]
                contexts = [item["context"] for item in both]
                functions = [parse_expr(c["resolved_func"].replace("^", "**")) for c in contexts]
                self.assertEqual(expand(functions[0] - functions[1]), 0)
                self.assertEqual(contexts[0]["upper"], contexts[1]["upper"])


if __name__ == "__main__":
    unittest.main()
