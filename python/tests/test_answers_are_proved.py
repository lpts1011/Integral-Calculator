"""Integrals whose wrong answers once looked confirmed: a pole between two equal floats, a
peak that every rule missed, a verdict read from samples, a number that did not belong to its
formula. The right values come from substitutions and series, not from this program."""

import math
import unittest

import calculation
import web_api
from landmarks import divisions, landmarks, probes
from parser_utils import evaluate_symbolic_function
from result_presenter import build_result_summary
from verification import verify


def solved(function, lower="", upper="", parameters=""):
    started = web_api.start(
        {"function": function, "lower": lower, "upper": upper, "parameters": parameters}
    )
    context, path = started["context"], started["path"]
    result = calculation.auto_result(path, context, timeout=None)
    record = calculation.build_record(path, result, context)
    return record, build_result_summary(record)


class NumberTests(unittest.TestCase):
    def check(self, value, *question, digits=9):
        with self.subTest(question=question):
            record, summary = solved(*question)
            shown = record["numeric_value"]
            if value == "divergent":
                self.assertEqual(summary["result"].get("text_key"), "divergent")
                return record
            self.assertIsNotNone(shown, summary)
            self.assertLessEqual(abs(shown - value), 10**-digits * abs(value))
        return record

    def test_a_pole_far_out_or_in_a_tiny_interval(self):
        for question in (
            ("1/(x-a)", "a-1", "a+1", "a=10^16"),
            ("1/(x-1/3)", "1/3-1/10^18", "1/3+1/10^18"),
            ("1/(x-a)", "a", "a+1/10^8", "a=10^9"),
            ("1/(x-a)", "a+1/10^8", "a", "a=10^9"),
            ("1/(sqrt(2)-x)^2", "sqrt(2)-1/10^18", "sqrt(2)"),
        ):
            record = self.check("divergent", *question)
            self.assertEqual(record["analysis"]["points"][0]["kind"], "pole")
        record = self.check(math.log(2), "1/(x-a)", "a+1", "a+2", "a=10^16")
        self.assertEqual((record["lower"], record["raw"]), ("10000000000000001", "log(2)"))
        self.check(-math.log(2), "1/(x-a)", "a+2", "a+1", "a=10^16")

    def test_a_narrow_peak_beside_something_larger(self):
        peak = "10^6*exp(-(10^6*x-123457)^2)"
        self.check(2.77245385090551603, f"1+{peak}", "0", "1")
        self.check(-2.77245385090551603, f"1+{peak}", "1", "0")
        quartic = 1.81280495411095416
        self.check(1 + quartic, "1+10^4*exp(-10^16*(x-23/47)^4)", "0", "1")
        self.check(3.14159264940653532e-9, "1/(1+10^18*(x-17/43)^2)", "0", "1")

    def test_a_pole_that_is_only_known_as_a_number(self):
        # The analysis once took its 45 digits for the exact place, and found no pole there.
        self.check("divergent", "x/(x^6-3*x^2-1)", "-2", "2")
        self.check("divergent", "1/(x^2-cos(x))", "0", "1")

    def test_a_peak_that_is_a_small_part_of_the_whole(self):
        area = 2 * math.gamma(7 / 6)  # exp(-t^6) over the whole line
        for k in (7, 9):
            question = f"1+exp(-(10^{k}*(x-116458/10^6))^6)", "0", "1"
            record = self.check(1 + area * 10.0**-k, *question, digits=14)
            self.assertNotEqual(str(record["raw"]), "1")
        self.check(area * 1e-9, "exp(-(10^9*(x-405585/10^6))^6)", "0", "1", digits=11)

    def test_a_singular_exponent_close_to_one(self):
        self.check(1e7 * 2 ** (1 / 2e7), "1/abs(x-sqrt(2))^(9999999/10000000)", "0", "sqrt(2)")
        self.check("divergent", "1/abs(x-sqrt(2))", "0", "sqrt(2)")

    def test_terms_that_cancel(self):
        for lower, value in (
            ("22000", 1.14519100929405114e-62),
            ("60000", 2.05062918671268448e-104),
        ):
            self.check(value, "exp(-sqrt(x))", lower, "inf")
        self.check(0.00411751966519919476, "(sin(x)-x+x^3/6)/x^4", "0", "1")
        self.check(-0.00138067651079094985, "(cos(x)-1+x^2/2-x^4/24)/x^6", "0", "1")

    def test_a_value_below_the_range_of_floats(self):
        record, summary = solved("exp(-sqrt(x))", "1000000", "inf")
        self.assertIsNone(record["numeric_value"])
        self.assertIn("10^{-431}", summary["result"]["latex"])

    def test_floors_with_a_million_steps(self):
        self.check(-0.5, "floor(1000000*x)-1000000*x", "0", "1")
        self.check(-1 / 3, "floor(10^6*x)-floor(10^6*x+1/3)", "0", "1")
        self.check(500000.5, "ceil(1000000*x)", "0", "1")
        self.check(-2 + 1 / 3, "floor(-3*x)+x^2", "0", "1")

    def test_powers_times_floor_of_a_power(self):
        zeta_half = -1.46035450880958681
        for question, value in (
            (("floor(1/x^2)*x^4", "0", "1"), 1.34148725725091717 / 5),
            (("(1/x-floor(1/x))/sqrt(x)", "0", "1"), -2 - 2 * zeta_half),
            (("1/x-floor(1/x)", "0", "1"), 1 - 0.577215664901532861),
            (("(x-floor(x)-1/2)/sqrt(x)", "1", "inf"), -0.0824391166213757987),
            (("x^3*floor(1/x^2)", "0", "1"), math.pi**2 / 24),
        ):
            self.check(value, *question)
        self.check("divergent", "floor(1/x)/sqrt(x)", "0", "1")
        self.check(1.72641360337887848, "1/(x*floor(sqrt(x))^2)", "1", "inf")

    def test_waves_inside_a_formula(self):
        self.check(0.774429907368406542, "abs(sin(x))/x^2", "1", "inf")
        self.check(0.58497670427, "ln(1+sin(x)^2/x^2)", "1", "inf", digits=8)

    def test_factors_that_cancel_but_for_single_points(self):
        first = 1.08441095055957389
        self.check(first, "sin(x)^2/(x^2*(1+cos(x)))", "1", "inf")
        self.check(2 - first, "sin(x)^2/(x^2*(1-cos(x)))", "1", "inf")
        self.check("divergent", "sin(x)^2/(x*(1+cos(x)))", "1", "inf")
        self.check("divergent", "1/(1+cos(x))", "0", "4")

    def test_the_principal_value_needs_a_proof(self):
        for tiny in ("10^36", "10^16"):
            record, _summary = solved(f"1/x+1+1/({tiny}*abs(x))", "-1", "1")
            self.assertIsNone(record.get("principal_value"))
        record, _summary = solved("1/x+1", "-1", "1")
        self.assertEqual(record["principal_value"]["raw"], "2")
        record, _summary = solved("1/x+10^6*exp(-(10^6*x-123457)^2)+1", "-1", "1")
        self.assertAlmostEqual(record["principal_value"]["value"], 3.77245385090551603, 9)

    def test_short_forms_are_shown(self):
        for question, raw in (
            (("exp(-sqrt(x))", "7", "inf"), "2*(1 + sqrt(7))*exp(-sqrt(7))"),
            (("exp(-sqrt(2*x+3))", "1", "inf"), "(1 + sqrt(5))*exp(-sqrt(5))"),
        ):
            with self.subTest(question=question):
                record, summary = solved(*question)
                self.assertEqual(str(record["raw"]), raw)
                self.assertIn("latex", summary["exact"])

    def test_a_grid_that_a_wave_fits_into(self):
        for function, value in (
            ("sin(64*pi*x)^2", 0.5),
            ("cos(128*pi*x)^2", 0.5),
            ("sin(128*pi*x)+cos(128*pi*x)", 0.0),
        ):
            with self.subTest(function=function):
                context = web_api.start(
                    {"function": function, "lower": "0", "upper": "1", "method": "Adaptive Simpson"}
                )["context"]
                _inputs, (number, _error, _parts) = calculation.run_numerical(
                    "Adaptive Simpson", context
                )
                self.assertAlmostEqual(number, value, 7)

    def test_a_form_that_comes_later_brings_its_number(self):
        record = {"type": "definite", "raw_type": "unevaluated", "raw": "", "numeric_value": 0.0}
        filled = calculation.with_exact_form({**record, "error": 1e-9}, "log(4)/2", "fricas")
        self.assertAlmostEqual(filled["numeric_value"], math.log(2), 15)
        self.assertIsNone(filled["error"])


class AntiderivativeTests(unittest.TestCase):
    def test_a_wrong_form_is_refused_at_the_peak(self):
        for function in ("1+exp(-(x-30)^2)*cos(x)", "1+1/(1+exp(100-x))", "1+exp(-(x-30)^2)"):
            with self.subTest(function=function):
                context = web_api.start({"function": function})["context"]
                wrong = {"kind": "indefinite", "raw_result": "log(exp(x))"}
                self.assertEqual(verify("exact", context, wrong), "failed")

    def test_the_gamma_form_is_right_on_both_sides(self):
        record, _summary = solved("exp(-x^4)")
        form = calculation._parse_answer(str(record["raw"]))
        x = next(iter(form.free_symbols))
        difference = form.subs(x, 1).evalf() - form.subs(x, -1).evalf()
        series = 2 * sum((-1) ** k / ((4 * k + 1) * math.factorial(k)) for k in range(20))
        self.assertAlmostEqual(float(difference), series, 12)

    def test_it_says_where_the_formula_holds(self):
        def notes(function):
            return " ".join(line["text"] for line in solved(function)[1]["analysis"])

        self.assertIn("jumps at x = −π, x = π", notes("1/(2+sin(x))"))
        self.assertIn("ln|u|", notes("1/(x+2)"))
        self.assertEqual(notes("x^2"), "")


class LandmarkTests(unittest.TestCase):
    def test_centres_and_widths(self):
        for function, centre, width in (
            ("exp(-(10^6*x-123457)^2)", 0.123457, 1e-6),
            ("exp(-10^16*(x-23/47)^4)", 23 / 47, 1e-4),
            ("1/(1+10^18*(x-17/43)^2)", 17 / 43, 1e-9),
            ("1/(1+exp(100-x))", 100, 1),
            ("1/(x^2+10^12+sin(x))", 0, 1e6),
        ):
            with self.subTest(function=function):
                found = landmarks(evaluate_symbolic_function(function))
                self.assertTrue(
                    any(
                        math.isclose(c, centre, rel_tol=1e-9, abs_tol=1e-9)
                        and math.isclose(w, width, rel_tol=1e-6)
                        for c, w in found
                    ),
                    found,
                )

    def test_ordinary_formulas_are_left_alone(self):
        for function in ("exp(-x^2)", "1/(x^2+1)", "sin(x)/x", "x^2*exp(-x)"):
            expr = evaluate_symbolic_function(function)
            self.assertEqual(divisions(expr, 0, 1), [])
            self.assertEqual(probes(expr), [])


if __name__ == "__main__":
    unittest.main()
