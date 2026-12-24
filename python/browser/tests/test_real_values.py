"""A real integral never gets a complex form as its exact value."""

import unittest


class RealValueTests(unittest.TestCase):
    """A form that is not real cannot be the value of a real integral."""

    def test_a_complex_form_is_not_shown_as_the_exact_value(self):
        import math

        from symbolic_methods import compute_tab1_result

        result = compute_tab1_result("log(x)/(1+x)", "0", "1", timeout=0)
        # SymPy's form has a spurious imaginary part; its real part is the value.
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "-pi**2/12"))
        self.assertAlmostEqual(result["numeric_value"], -(math.pi**2) / 12, places=9)

    def test_a_complex_form_with_a_wrong_real_part_gives_the_number(self):
        from unittest.mock import patch

        import symbolic_methods

        from solving import I, pi

        with patch.object(symbolic_methods, "safe_integrate", return_value=pi + I):
            result = symbolic_methods._compute_tab1_result_direct("log(x)/(1+x)", "0", "1")
        self.assertEqual(result["raw_type"], "unevaluated")
        self.assertAlmostEqual(result["numeric_value"], -0.822467033424, places=9)

    def test_a_complex_improper_form_is_not_exact(self):
        from unittest.mock import patch

        import symbolic_methods

        from solving import I, pi

        with patch.object(symbolic_methods, "safe_integrate", return_value=2 * pi + I):
            result = symbolic_methods._compute_general_integral_direct("1/(1+x^2)", "-oo", "oo")
        self.assertEqual(result["type"], "unevaluated")

    def test_a_complex_integrand_keeps_its_exact_value(self):
        from symbolic_methods import compute_tab1_result

        result = compute_tab1_result("sqrt(x)", "-1", "0", timeout=0)
        self.assertEqual((result["raw_type"], result["raw_result"]), ("exact", "2*I/3"))


if __name__ == "__main__":
    unittest.main()
