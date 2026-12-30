import json
import os
import subprocess
import sys
import unittest

import web_api
from calculation import read_context
from error_utils import friendly_error_message
from i18n import ui_text

PYTHON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def request(function="x^2", lower="0", upper="1", method="Auto", parameters=""):
    return {
        "function": function,
        "parameters": parameters,
        "lower": lower,
        "upper": upper,
        "method": method,
    }


def ctx(function="x^2", lower="0", upper="1"):
    return read_context(function, "", lower, upper)


def modules_after_import(*names):
    probe = "any(m == n or m.startswith(n + '.') for m in sys.modules)"
    code = f"import sys, web_api; print(','.join(n for n in {names!r} if {probe}))"
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=PYTHON_DIR, capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


class WebApiTests(unittest.TestCase):
    def test_checked_engines_share_pole_analysis(self):
        for engine in ("auto", "rubi", "sympy"):
            for func in ("1/x", "1/x^2"):
                started = web_api.start(dict(request(func, "-1", "1"), engine=engine))
                result = web_api.exact(started["context"], started["path"])
                self.assertEqual(result["model"]["result"]["text_key"], "divergent")
                self.assertTrue(result["model"]["analysis"])

    def test_step_and_comparison_data(self):
        data = dict(request(method="Simpson"), delta="0.25")
        self.assertIn("n = 4", web_api.preview(data))
        context = web_api.start(data)["context"]
        result = web_api.numerical(context, "Simpson")
        self.assertEqual(len(result["plot"][4][0]), 2)
        json.dumps(result, allow_nan=False)
        compared = web_api.compare(context, "numerical")
        self.assertEqual(len(compared["rows"]), 10)
        self.assertIn("Most accurate", str(compared))
        data.update(method="Gaussian Quadrature", delta="bad")
        self.assertEqual(web_api.start(data)["context"]["delta"], "")

    def test_start_exact(self):
        out = web_api.start(request())
        self.assertEqual(out["path"], "exact")
        self.assertIs(out["needs_exact"], True)

    def test_exact_payload_is_json(self):
        out = web_api.exact(ctx(), "exact")
        json.dumps(out)
        self.assertEqual(out["model"]["exact"]["latex"], r"\frac{1}{3}")
        self.assertTrue(out["steps"])
        self.assertEqual(out["plot"][1:3], [0.0, 1.0])
        self.assertIsNone(out["model"]["elapsed"])
        self.assertEqual(out["theme"], "Classic")

    def test_mathlive_nested_odd_roots_and_graph(self):
        started = web_api.start(request(function="root(3)(root(3)(x)-1)"))
        self.assertNotIn("error", started)
        result = web_api.exact(started["context"], started["path"])
        self.assertNotIn("error", result)
        self.assertEqual(result["display"], "-81/140")
        self.assertEqual(result["steps"][0]["key"], "step_substitution")
        self.assertIn("<svg", web_api.graph_svg(result["plot"]))

    def test_invalid_input_message(self):
        out = web_api.start(request(function="sin("))
        self.assertIn("error", out)
        try:
            read_context("sin(", "", "0", "1")
        except Exception as exc:
            expected = "Error in integration: " + friendly_error_message(
                exc, "sin(", "0", "1", table=ui_text("English").get("message_text")
            )
        self.assertEqual(out["error"], expected)

    def test_unknown_name_hint(self):
        out = web_api.start(request(function="sinx(x)"))
        self.assertIn("Did you mean sin(x)?", out["error"])

    def test_numerical_path(self):
        out = web_api.start(request(method="Adaptive Simpson"))
        self.assertEqual(out["path"], "numerical")
        self.assertIs(out["needs_exact"], False)
        result = web_api.numerical(out["context"], "Adaptive Simpson")
        json.dumps(result)
        self.assertTrue(result["model"]["result"]["latex"])

    def test_fallback_payload(self):
        out = web_api.fallback(ctx("exp(-x^2)"), "exact")
        self.assertTrue(out["model"]["result"]["latex"].startswith(r"\approx 0.7468"))

    def test_divergent_integral_keeps_its_verdict_in_the_summary(self):
        out = web_api.exact(ctx("sqrt(1+1/x^4)"), "exact")
        self.assertEqual(out["display"], "Divergent")
        self.assertEqual(out["model"]["result"], {"text_key": "divergent"})
        self.assertEqual(out["steps"][-1]["key"], "step_diverges")

    def test_large_and_small_finite_improper_integrals_retain_their_exponent(self):
        for power, exponent in ((310, 309), (-330, -331)):
            with self.subTest(power=power):
                out = web_api.exact(ctx(f"10^({power})*exp(-x)/(1+x^3)", "0", "inf"), "improper")
                self.assertIn("6.28255439", out["display"])
                self.assertIn(str(exponent), out["display"])
                self.assertIn(f"10^{{{exponent}}}", out["model"]["result"]["latex"])

    def test_graph_svg_courier(self):
        svg = web_api.graph_svg(["x**2", 0.0, 1.0, None])
        self.assertTrue(svg.startswith("<?xml"))
        self.assertIn("Courier New", svg)

    def test_graph_svg_nothing_to_draw(self):
        self.assertIsNone(web_api.graph_svg(["x**2", 1.0, 1.0, None]))

    def test_examples_ascii(self):
        rows = web_api.examples()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[2]["method"], "Adaptive Simpson")
        self.assertEqual(rows[3]["parameters"], "a=2")
        json.dumps(rows)

    def test_methods_match_engine(self):
        from calculation import AUTO_METHOD, NUMERICAL_METHODS

        methods = web_api.methods()
        self.assertEqual(methods, [AUTO_METHOD, *NUMERICAL_METHODS])
        self.assertEqual(methods[0], "Auto")
        self.assertIn("Adaptive Simpson", methods)
        self.assertEqual(len(methods), len(set(methods)))
        json.dumps(methods)

    def test_result_labels(self):
        labels = web_api.labels()
        self.assertEqual(tuple(labels), web_api.LABEL_KEYS)
        for key in ("exact_result", "integral_result", "total_time", "integration_steps"):
            self.assertEqual(labels[key], ui_text("English")[key])
        self.assertTrue(all(label.strip() for label in labels.values()))

    def test_no_qt_imported(self):
        self.assertNotIn("PySide6", modules_after_import("PySide6"))

    def test_import_is_light(self):
        self.assertEqual(modules_after_import("matplotlib", "scipy"), "")


IMPROPER_UNEVALUATED = "1/(1+x^3+x^5) on 0..inf"


class DesktopFlowTests(unittest.TestCase):
    """web_api.exact gives the model the desktop tab builds (calculation.auto_result)."""

    def desktop_model(self, path, context):
        from calculation import auto_result, build_record
        from result_presenter import build_result_summary

        return build_result_summary(
            build_record(path, auto_result(path, context, timeout=None), context)
        )

    def test_exact_matches_desktop_for_parity_cases(self):
        from web_parity_cases import CASES

        checked = []
        for case in CASES:
            started = web_api.start(case)
            if not started["needs_exact"]:
                continue
            with self.subTest(case["label"]):
                context, path = started["context"], started["path"]
                out = web_api.exact(context, path)
                self.assertIn("model", out, out)
                self.assertEqual(out["model"], self.desktop_model(path, context))
                checked.append(case["label"])
        self.assertIn(IMPROPER_UNEVALUATED, checked)
        self.assertGreaterEqual(len(checked), 10)

    def test_unevaluated_improper_shows_the_numerical_value(self):
        from calculation import exact_attempt

        context = ctx("1/(1+x^3+x^5)", "0", "inf")
        self.assertEqual(exact_attempt(context, timeout=None)["type"], "unevaluated")
        out = web_api.exact(context, "improper")
        self.assertTrue(out["display"].startswith("≈ 0.91128632"), out["display"])
        self.assertTrue(out["model"]["result"]["latex"].startswith(r"\approx 0.9112863"))


class TimeoutMessageTests(unittest.TestCase):
    def desktop_text(self, error, function, lower="", upper=""):
        # What IntegralTab._show_error shows for the error.
        return "Error in integration: " + friendly_error_message(
            error, function, lower, upper, table=ui_text("English").get("message_text")
        )

    def test_indefinite_timeout_gives_the_desktop_error(self):
        from symbolic_methods import SymbolicTimeoutError, symbolic_timeout_message

        started = web_api.start(request(function="exp(x^2)", lower="", upper=""))
        self.assertEqual(started["path"], "exact")
        error = SymbolicTimeoutError(symbolic_timeout_message(8))
        self.assertEqual(started["timeout_error"], self.desktop_text(error, "exp(x^2)"))
        self.assertIn("Symbolic integration exceeded 8 seconds.", started["timeout_error"])
        self.assertIn("Try numerical integration", started["timeout_error"])

    def test_page_limit_is_named_in_the_message(self):
        started = web_api.start({**request(lower="", upper=""), "limit_seconds": 20.0})
        self.assertIn("exceeded 20 seconds.", started["timeout_error"])

    def test_desktop_worker_uses_the_same_message(self):
        import time

        import symbolic_service
        from symbolic_methods import symbolic_timeout_message

        with self.assertRaises(TimeoutError) as caught:
            symbolic_service.run_isolated(time.sleep, (5,), 0.3)
        self.assertEqual(str(caught.exception), symbolic_timeout_message(0.3))

    def test_definite_and_improper_fall_back(self):
        self.assertIsNone(web_api.start(request())["timeout_error"])
        self.assertIsNone(web_api.start(request(lower="0", upper="inf"))["timeout_error"])
        self.assertIsNone(web_api.start(request(method="Simpson"))["timeout_error"])


class ParityCasesTests(unittest.TestCase):
    def test_labels_are_unique(self):
        from web_parity_cases import CASES

        labels = [case["label"] for case in CASES]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertGreaterEqual(len(labels), 17)

    def test_every_case_starts_without_error(self):
        from web_parity_cases import CASES

        for case in CASES:
            with self.subTest(case["label"]):
                self.assertNotIn("error", web_api.start(case))


class StepBudgetTests(unittest.TestCase):
    """Building the steps gets what the calculation left of the page's time."""

    def test_the_rest_of_the_time(self):
        now = web_api.time.monotonic()
        for taken, left in ((2.0, 5.0), (7.9, 0.5), (30.0, 0.5)):
            with self.subTest(taken=taken):
                found = web_api._left_for_steps({"limit_seconds": 8}, now - taken)
                self.assertAlmostEqual(found, left, places=1)
        self.assertIsNone(web_api._left_for_steps({}, now))

    def test_the_page_says_how_long(self):
        started = web_api.start({"function": "x^2", "limit_seconds": 8})
        self.assertEqual(started["context"]["limit_seconds"], 8)


if __name__ == "__main__":
    unittest.main()
