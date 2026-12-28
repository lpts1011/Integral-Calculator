"""Cross-mode inputs must keep their meaning on both sides of the transfer."""

import unittest

import web_api


class StudioTests(unittest.TestCase):
    def test_principal_value_is_separate_and_reverses(self):
        for a, b, expected in [("-1", "2", "log(2)"), ("2", "-1", "-log(2)")]:
            started = web_api.start(dict(function="1/t", variable="t", lower=a, upper=b))
            value = web_api.exact(started["context"], started["path"])
            self.assertEqual(value["model"]["result"]["text_key"], "divergent")
            self.assertEqual(value["principal"], expected)
            self.assertFalse(value["decimal"])
            self.assertNotIn("plain", value)
            lesson = value["methods"][-1]
            self.assertEqual(lesson["label"], "Principal value")
            self.assertIn(r"\varepsilon", lesson["steps"][1]["latex"])
            self.assertIn("dt", lesson["steps"][1]["latex"])

    def test_graph_coordinates(self):
        data = web_api.graph_data(["x**2", 2, -1, None])
        self.assertEqual(data["limits"], [2, -1])
        self.assertAlmostEqual(data["ys"][0], 1.3**2)
        self.assertAlmostEqual(data["ys"][-1], 2.3**2)
        self.assertLess(data["domain"][0], -1)

    def test_slider_clash(self):
        result = web_api.start(dict(function="a*x", lower="0", upper="a", parameters="a=5"))
        transfer = result["transfer"]
        self.assertEqual(transfer["values"], {"a": "5"})
        self.assertEqual(transfer["upper"], "a")
        self.assertEqual(transfer["resolvedLimits"], ["0", "5"])
        self.assertEqual(transfer["filled"], "5*x")
        self.assertEqual(web_api.exact(result["context"], result["path"])["display"], "125/2")

    def test_parameters_only_in_limits(self):
        inputs = dict(function="t", variable="t", lower="-b", upper="sqrt(a)", parameters="a=9,b=1")
        result = web_api.start(inputs)
        self.assertEqual(result["transfer"]["resolvedLimits"], ["-1", "3"])
        self.assertEqual(result["transfer"]["variable"], "t")
        self.assertEqual(web_api.exact(result["context"], result["path"])["display"], "4")
        self.assertIn("n = 8", web_api.preview(dict(inputs, method="Simpson", delta="0.5")))

    def test_real_branch_and_reversed_bounds(self):
        result = web_api.start(dict(function="x^(1/3)", lower="a", upper="-a", parameters="a=1"))
        self.assertEqual(result["transfer"]["resolvedLimits"], ["1", "-1"])
        value = web_api.exact(result["context"], result["path"])
        self.assertEqual(value["display"], "0")
        svg = web_api.graph_svg(value["plot"])
        self.assertIn("integral-area-", svg)
        self.assertIn('data-reverse="true"', svg)

    def test_limit_cannot_depend_on_the_integration_variable(self):
        request = dict(function="t", variable="t", lower="a", upper="a+t", parameters="a=1")
        self.assertIn("error", web_api.start(request))

    def test_integrable_power_close_to_a_pole(self):
        for function in ("x^(-99/100)", "(1-x)^(-99/100)"):
            for a, b, expected in (("0", "1", "100"), ("1", "0", "-100")):
                started = web_api.start(dict(function=function, lower=a, upper=b))
                result = web_api.exact(started["context"], started["path"])
                self.assertEqual(result["model"]["exact"]["latex"], expected)

    def test_oscillatory_tails_keep_their_exact_forms(self):
        for body, expected, name in (
            ("sin(1/x)/x", 0.624713256427714, "Si"),
            ("cos(1/x)/x", -0.337403922900968, "Ci"),
            ("sin(1/x)/x^(3/2)", 0.632777533868738, "fresnels"),
            ("cos(1/x)/x^(3/2)", -0.555734338485044, "fresnelc"),
        ):
            for a, b, sign in (("0", "1", 1), ("1", "0", -1)):
                started = web_api.start(dict(function=body, lower=a, upper=b))
                result = web_api.exact(started["context"], started["path"])
                self.assertAlmostEqual(float(result["decimal"]), sign * expected, places=11)
                self.assertIn(name, result["display"])
                self.assertIn("latex", result["model"]["exact"])

    def test_genuine_poles_are_not_removed(self):
        for body in ("1/x", "x^(-101/100)", "sin(1/x)/x^2"):
            started = web_api.start(dict(function=body, lower="0", upper="1"))
            result = web_api.exact(started["context"], started["path"])
            self.assertEqual(result["model"]["result"]["text_key"], "divergent")
