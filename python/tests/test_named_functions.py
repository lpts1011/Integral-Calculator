"""Exact values with Si, Ei, erf and the like: shown, explained, and equal to their number."""

import unittest

import calculation
from result_presenter import build_result_summary

CASES = (
    ("sin(x)/x", "0", "pi", 1.8519370519824662, "function_Si"),
    ("exp(-x^2)", "0", "1", 0.7468241328124271, "function_erf"),
    ("1/ln(x)", "2", "3", 1.1184248145496993, "function_li"),
    ("exp(x)/x", "1", "2", 3.0591165396459534, "function_Ei"),
    # simplify made these differ from their numbers by a multiple of pi*i.
    ("exp(-x)/x", "1", "inf", 0.2193839343955203, "function_Ei"),
    ("exp(-2*x)*ln(x)", "1", "inf", 0.02445025535403056, "function_Ei"),
    ("exp(-x)/(x+1)", "0", "inf", 0.5963473623231941, "function_Ei"),
    ("exp(-3*x)/x^2", "inf", "1", -0.0106419250852728, "function_Ei"),
    ("x*exp(-x/2)*ln(x)", "1", "inf", 4.66521701795518, "function_Ei"),
    # Real, but written with i.
    ("exp(-2*x)*sin(x)", "inf", "1", -0.0601766787453592, None),
    ("ln(x)*exp(-x)", "0", "inf", -0.5772156649015329, "function_EulerGamma"),
)


class NamedFunctionTests(unittest.TestCase):
    def test_the_form_on_the_screen_is_the_value(self):
        for function, lower, upper, value, explained in CASES:
            with self.subTest(function=function, lower=lower, upper=upper):
                context = calculation.read_context(function, "", lower, upper)
                path = calculation.choose_path("Auto", context)
                result = calculation.auto_result(path, context, timeout=8)
                form = result["expr"] if path == "improper" else result["raw_result"]
                form = calculation._parse_answer(str(form))
                self.assertAlmostEqual(complex(form.evalf(20)), value, 10)
                exact = build_result_summary(
                    {"type": path if path == "improper" else "definite", "raw": str(form)}
                    | {"raw_type": "exact", "numeric_value": value}
                )["exact"]
                self.assertNotRegex(exact["latex"], r"\bi\b")
                self.assertEqual(exact.get("explained"), [explained] if explained else None)


if __name__ == "__main__":
    unittest.main()
