"""Integrals that diverge at a point no leading power describes, and their neighbours that
do not. A finite F(b) - F(a) or a symmetry must never stand for one of them."""

import json
import math
import unittest

import calculation
import integral_analysis
import web_api
from symbolic_service import BESIDE, MAIN

DIVERGENT = (
    ("exp(1/(1-x))", "0", "1"),
    ("exp(1/(2-x))", "0", "2"),
    ("exp(1/x)", "0", "1"),
    ("x*exp(1/x)", "0", "1"),
    ("sinh(1/x)", "-1", "1"),
    ("ln(abs(x))^2/x", "-2", "2"),
    ("ln(abs(x))/x", "-1", "1"),
    ("ln(abs(x-1))/(x-1)", "0", "2"),
    ("tan(x)*ln(abs(cos(x)))", "0", "pi"),
    ("exp(1/x^2)/x^3", "-1", "2"),
    ("exp(-1/x)/x^2", "-1", "1"),
    ("exp(tan(x))*sec(x)^2", "0", "pi"),
    ("cos(1/x)/x^2", "-1", "1"),
    ("1/(x*ln(x))", "0", "1/2"),
    ("floor(1/x)", "0", "1"),
    ("ceil(1/x)", "0", "1"),
    ("x*floor(1/x^2)", "0", "1"),
    ("1/(x-1)+floor(x)", "0", "3"),
    ("floor(x)/(x-2)", "1", "3"),
)
CONVERGENT = (
    ("1/(x*ln(x)^2)", "0", "1/2", 1 / math.log(2)),
    ("ln(x)^2/sqrt(x)", "0", "1", 16),
    ("exp(-1/x)/x^2", "0", "1", math.exp(-1)),
    ("sin(1/x)/x", "0", "1", 0.6247132564277136),
    ("sin(1/x)/x", "-1", "0", 0.6247132564277136),
    ("cos(1/x)/x", "-1", "0", 0.33740392290096813),
    ("exp(1/x)/(x^2*(1+exp(1/x))^2)", "-1", "1", 2 / (1 + math.e)),
    ("floor(x)/sqrt(x)", "0", "2", 2 * math.sqrt(2) - 2),
)


def solve(function, lower, upper, engine="auto"):
    request = {"function": function, "lower": lower, "upper": upper, "engine": engine}
    started = web_api.start(request)
    result = web_api.exact(started["context"], started["path"])
    json.dumps(result, allow_nan=False)  # The page and the Mac app read strict JSON.
    return result


def setUpModule():
    if MAIN is not BESIDE:
        # As desktop/canvas_worker.py sets it.
        unittest.addModuleCleanup(setattr, web_api, "ENGINE_SECONDS", web_api.ENGINE_SECONDS)
        web_api.ENGINE_SECONDS = 8


class DivergenceTests(unittest.TestCase):
    def test_divergent(self):
        for function, lower, upper in DIVERGENT:
            with self.subTest(function=function, lower=lower, upper=upper):
                result = solve(function, lower, upper)
                self.assertNotIn("error", result)
                self.assertEqual(result["model"]["result"].get("text_key"), "divergent")

    def test_every_engine_says_so(self):
        for engine in ("sympy", "rubi"):
            for function, lower, upper in (
                ("exp(1/(1-x))", "0", "1"),
                ("exp(-1/x)/x^2", "-1", "1"),
                ("ln(abs(x))/x", "-1", "1"),
            ):
                with self.subTest(engine=engine, function=function):
                    result = solve(function, lower, upper, engine)
                    self.assertEqual(result["model"]["result"].get("text_key"), "divergent")

    def test_the_steps_explain_a_pole_beside_floor(self):
        self.assertGreaterEqual(len(solve("floor(x)/(x-2)", "1", "3")["steps"]), 3)

    def test_convergent(self):
        for function, lower, upper, value in CONVERGENT:
            with self.subTest(function=function, lower=lower, upper=upper):
                result = solve(function, lower, upper)
                self.assertNotIn("error", result)
                self.assertAlmostEqual(float(result["decimal"]), value, places=8)

    def test_the_analysis_holds_only_finite_numbers(self):
        for function in ("exp(1/x)", "exp(1/x^2)", "ln(x)/x"):
            report = integral_analysis.analyze_bounds(function, "0", "1")
            with self.subTest(function=function):
                json.dumps(report, allow_nan=False)
                self.assertEqual(report["convergence"], "divergent")

    def test_an_infinite_number_confirms_nothing(self):
        result = {"kind": "definite", "numeric_value": math.inf}
        self.assertFalse(calculation._matches_the_number("exact", result, "1"))


if __name__ == "__main__":
    unittest.main()
