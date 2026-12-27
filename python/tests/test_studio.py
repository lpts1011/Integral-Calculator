"""Cross-mode inputs must keep their meaning on both sides of the transfer."""

import unittest

import web_api


class StudioTests(unittest.TestCase):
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
