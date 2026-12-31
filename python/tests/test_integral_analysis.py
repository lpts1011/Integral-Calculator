import unittest

from integral_analysis import analysis_lines, analyze_bounds


def kinds(report):
    return {point["text"]: point["kind"] for point in report["points"]}


class SingularityTests(unittest.TestCase):
    def test_a_double_pole_inside_the_interval_diverges(self):
        report = analyze_bounds("1/x**2", "-1", "1")
        self.assertEqual(kinds(report), {"0": "pole"})
        self.assertEqual(report["convergence"], "divergent")
        self.assertTrue(report["pole_inside"])

    def test_a_simple_pole_diverges_even_though_its_principal_value_exists(self):
        report = analyze_bounds("1/x", "-1", "1")
        self.assertEqual(report["convergence"], "divergent")

    def test_a_pole_of_a_non_rational_integrand_is_found(self):
        report = analyze_bounds("tan(x)", "0", "3")
        self.assertEqual(kinds(report), {"pi/2": "pole"})
        self.assertEqual(report["convergence"], "divergent")

    def test_an_inverse_square_root_is_integrable(self):
        report = analyze_bounds("1/sqrt(Abs(x))", "-1", "1")
        self.assertEqual(kinds(report), {"0": "integrable"})
        self.assertEqual(report["convergence"], "convergent")

    def test_a_logarithm_at_an_end_is_integrable(self):
        report = analyze_bounds("log(x)", "0", "2")
        self.assertEqual(kinds(report), {"0": "integrable"})
        self.assertEqual(report["convergence"], "convergent")

    def test_a_removable_point_is_bounded(self):
        report = analyze_bounds("sin(x)/x", "-1", "1")
        self.assertEqual(kinds(report), {"0": "bounded"})
        self.assertEqual(report["convergence"], "convergent")

    def test_a_continuous_integrand_has_no_points(self):
        report = analyze_bounds("1/(2 + cos(x))", "0", "2*pi")
        self.assertEqual(report["points"], [])
        self.assertEqual(report["convergence"], "convergent")
        self.assertFalse(report["pole_inside"])

    def test_powers_of_a_logarithm_decide_beside_one_over_x(self):
        # Sampling cannot tell these apart; the leading term can.
        for func, convergence in (
            ("1/(x*log(x))", "divergent"),
            ("1/(x*log(x)^2)", "convergent"),
            ("1/(x*log(x)*log(-log(x)))", "divergent"),
            ("1/(x*log(x)*log(-log(x))^2)", "convergent"),
        ):
            with self.subTest(func=func):
                report = analyze_bounds(func, "0", "1/10")
                self.assertEqual(report["convergence"], convergence)

    def test_what_no_theorem_covers_is_left_undecided(self):
        report = analyze_bounds("sin(x)/(1+sin(x)/x)", "1", "oo")
        self.assertEqual(report["convergence"], "unknown")
        self.assertFalse(report["pole_inside"])

    def test_a_wave_in_a_formula_lies_between_its_ends(self):
        self.assertTrue(analyze_bounds("1/(x+x^2*sin(1/x))", "0", "1")["pole_inside"])
        for function, verdict in (
            ("1/(x^2/(1+x/10^10)+sin(x))", "divergent"),
            ("1/(x^2+10^12+sin(x))", "convergent"),
            ("(x+sin(x))^(-1001/1000)", "convergent"),
            ("(x+sin(x))^(-1)", "divergent"),
            ("(x+sin(x))^(-999/1000)", "divergent"),
            ("sin(x)/(sqrt(x)+sin(x))", "divergent"),
            ("ln(1+sin(x)/sqrt(x))", "divergent"),
            ("ln(1+sin(x)/x)", "conditional"),
            ("(sin(x)+10^(-7))/x", "divergent"),
            ("1/(1+x*abs(sin(x)))", "divergent"),
        ):
            with self.subTest(function=function):
                self.assertEqual(analyze_bounds(function, "4", "oo")["tails"][0]["kind"], verdict)

    def test_an_exponent_is_not_rounded(self):
        for p, inside in (("9999999/10^7", False), ("1", True), ("10000001/10^7", True)):
            for centre in ("1/3", "sqrt(2)", "pi"):
                with self.subTest(p=p, centre=centre):
                    report = analyze_bounds(f"1/abs(x-{centre})^({p})", centre, f"{centre}+1")
                    self.assertEqual(report["pole_inside"], inside)

    def test_symmetry_is_named_only_when_it_is_proved(self):
        self.assertEqual(analyze_bounds("x", "-1", "1")["symmetry"], "odd")
        self.assertEqual(analyze_bounds("exp(-10000*x^2)", "-1", "1")["symmetry"], "even")
        self.assertIsNone(analyze_bounds("x+exp(-10000*x^2)", "-1", "1")["symmetry"])

    def test_a_part_where_the_integrand_is_not_real_is_reported(self):
        report = analyze_bounds("sqrt(x)", "-1", "1")
        self.assertEqual(report["gaps"], ["[-1, 0)"])

    def test_near_critical_and_oscillatory_endpoints(self):
        for func in ("x^(-99/100)", "sin(1/x)/x", "sin(1/x)/x^(3/2)"):
            with self.subTest(func=func):
                self.assertFalse(analyze_bounds(func, "0", "1")["pole_inside"])
        self.assertTrue(analyze_bounds("x^(-101/100)", "0", "1")["pole_inside"])

    def test_scale_independent_tail(self):
        report = analyze_bounds("exp(-x/10000000000)", "0", "oo")
        self.assertEqual(report["convergence"], "convergent")


class TailTests(unittest.TestCase):
    def test_fast_decay_converges(self):
        self.assertEqual(analyze_bounds("exp(-x)", "0", "oo")["convergence"], "convergent")

    def test_slow_decay_diverges(self):
        report = analyze_bounds("1/sqrt(x + 1)", "0", "oo")
        self.assertEqual(report["tails"], [{"end": "∞", "kind": "divergent"}])
        self.assertEqual(report["convergence"], "divergent")
        # Only a pole on the finite part decides the result before the engines.
        self.assertFalse(report["pole_inside"])

    def test_an_oscillating_tail_is_decided_by_the_areas_of_its_waves(self):
        for func, kind, convergence in (
            ("sin(x)/x", "conditional", "convergent"),
            ("sin(x^2)", "conditional", "convergent"),
            ("sin(x)", "divergent", "divergent"),
            ("abs(sin(x))/x", "divergent", "divergent"),
        ):
            with self.subTest(func=func):
                report = analyze_bounds(func, "1", "oo")
                self.assertEqual(report["tails"], [{"end": "∞", "kind": kind}])
                self.assertEqual(report["convergence"], convergence)


class SymmetryTests(unittest.TestCase):
    def test_an_odd_integrand_on_a_symmetric_interval(self):
        report = analyze_bounds("x**3*cos(x)", "-5", "5")
        self.assertEqual(report["symmetry"], "odd")
        self.assertTrue(report["zero_by_symmetry"])

    def test_an_odd_integrand_with_a_pole_is_not_zero(self):
        report = analyze_bounds("1/x", "-1", "1")
        self.assertEqual(report["symmetry"], "odd")
        self.assertFalse(report["zero_by_symmetry"])

    def test_an_odd_integrand_on_the_whole_line_is_not_assumed_zero(self):
        report = analyze_bounds("x", "-oo", "oo")
        self.assertFalse(report["zero_by_symmetry"])

    def test_an_even_integrand(self):
        report = analyze_bounds("x**2 + cos(x)", "-2", "2")
        self.assertEqual(report["symmetry"], "even")
        self.assertFalse(report["zero_by_symmetry"])

    def test_no_symmetry_on_an_unsymmetric_interval(self):
        self.assertIsNone(analyze_bounds("x**3", "-1", "2")["symmetry"])

    def test_whole_periods(self):
        report = analyze_bounds("sin(x)**2", "0", "4*pi")
        self.assertEqual(report["period"], "pi")
        self.assertEqual(report["periods"], 4)


class IndefiniteTests(unittest.TestCase):
    def test_the_domain_of_an_antiderivative(self):
        report = analyze_bounds("1/x", "", "")
        self.assertEqual(report["domain"], "(-∞, 0) ∪ (0, ∞)")

    def test_a_continuous_integrand_has_no_domain_note(self):
        self.assertIsNone(analyze_bounds("x**2", "", "")["domain"])


class LineTests(unittest.TestCase):
    def test_lines_explain_a_divergent_pole(self):
        lines = analysis_lines(analyze_bounds("1/x**2", "-1", "1"))
        texts = [line["text"] for line in lines]
        self.assertTrue(any("x = 0" in text and "diverges" in text for text in texts))
        self.assertEqual(lines[0]["class"], "warning")

    def test_lines_explain_symmetry(self):
        texts = [line["text"] for line in analysis_lines(analyze_bounds("x**3", "-2", "2"))]
        self.assertTrue(any("odd" in text.lower() for text in texts))

    def test_no_report_gives_no_lines(self):
        self.assertEqual(analysis_lines(None), [])


if __name__ == "__main__":
    unittest.main()
