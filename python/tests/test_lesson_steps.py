"""Worked steps for the integrals of a calculus course, checked line by line."""

import threading
import time
import unittest

import calculation
import mpmath
import teaching_steps
from parser_utils import evaluate_symbolic_function, x_sym
from result_presenter import build_methods, build_symbolic_steps
from step_explainer import build_steps_for_record
from teaching_steps import derive_antiderivative
from time_limits import time_limit

import solving
from solving import Integral, S, sign
from solving.parsing.solving_parser import parse_expr

ANSWER_ONLY = {"step_antiderivative", "step_calculated_value", "step_rules", "step_giac"}

# A function and a kind of step that its derivation must contain.
METHODS = (
    ("cos(x)/(1+sin(x)^2)", "step_substitution"),
    ("1/(1+sin(x))", "step_conjugate"),
    ("1/(1+cos(x))", "step_identity"),
    ("1/(5+4*cos(x))", "step_substitution"),
    ("1/(sin(x)+cos(x))", "step_identity"),
    ("sin(x)/(sin(x)+cos(x))", "step_partial_fractions"),
    ("1/(4*sin(x)^2+9*cos(x)^2)", "step_substitution"),
    ("sin(2*x)/(1+sin(x)^4)", "step_substitution"),
    ("cot(x)*log(sin(x))", "step_substitution"),
    ("sinh(x)^2", "step_identity"),
    ("cosh(x)^3", "step_substitution"),
    ("1/cosh(x)", "step_substitution"),
    ("exp(x)*sinh(x)", "step_identity"),
    ("tanh(x)^3", "step_identity"),
    ("asinh(x)", "step_parts_formula"),
    ("acosh(x)", "step_parts_formula"),
    ("asin(x)^2", "step_parts_formula"),
    ("x/(1+sin(x))", "step_parts_formula"),
    ("x*2^x", "step_parts_formula"),
    ("1/(x*(1+log(x)^2))", "step_substitution"),
    ("x*exp(x)/(x+1)^2", "step_product_rule"),
    ("1/(x^2*sqrt(x^2-9))", "step_trig_substitution"),
    ("1/(4-x^2)^(3/2)", "step_trig_substitution"),
    ("sqrt(4-x^2)", "step_trig_substitution"),
    ("sqrt(x^2+1)/x^2", "step_parts_formula"),
    ("1/(x*sqrt(x^2-1))", "step_substitution"),
    ("sqrt((1-x)/(1+x))", "step_identity"),
    ("sqrt((x+1)/(x-1))", "step_substitution"),
    ("1/(sqrt(x)+x^(1/3))", "step_substitution"),
    ("1/(sqrt(x+1)+sqrt(x))", "step_conjugate"),
    ("x/(x^4+2*x^2+5)", "step_substitution"),
    ("(x^2+1)/(x^4+1)", "step_substitution"),
    ("sqrt(1-sin(2*x))", "step_keep_sign"),
)
OLDER = ("1/(x^4+4)", "x/(x^2+2*x+2)", "sin(sqrt(x))", "atan(sqrt(x))", "exp(x)*sin(x)")


def derived(text):
    return derive_antiderivative(evaluate_symbolic_function(text), x_sym)


def record_for(func, lower="", upper=""):
    context = calculation.read_context(func, "", lower, upper)
    path = calculation.choose_path(calculation.AUTO_METHOD, context)
    result = calculation.auto_result(path, context, timeout=8)
    return calculation.build_record(path, result, context)


def keys_of(record):
    return [step["key"] for step in build_symbolic_steps(record)]


class KeptSign(solving.Function):
    """sign(A), constant wherever it is differentiated here."""

    def fdiff(self, _index=1):
        return S.Zero


def derivative_of_line(text):
    """The derivative of (left − right) of a line in one variable, or None."""
    if text.count(" = ") != 1 or "Integral(" not in text:
        return None
    left, right = (
        parse_expr(part, local_dict={"Integral": Integral}) for part in text.split(" = ")
    )
    variables = [{i.variables[0] for i in side.atoms(Integral)} for side in (left, right)]
    if not variables[0] or variables[1] - variables[0]:
        return None  # The two sides of a change of variable.
    (x,) = variables[0]
    total = S.Zero
    for side, factor in ((left, 1), (right, -1)):
        for term in solving.Add.make_args(solving.expand(side)):
            inside = [i for i in term.atoms(Integral)]
            if inside:
                total += factor * (term / inside[0]) * inside[0].function
            else:
                total += factor * term.replace(sign, KeptSign).diff(x)
    return x, total.replace(KeptSign, sign)


class LineTests(unittest.TestCase):
    def assert_line_is_true(self, text):
        line = derivative_of_line(text)
        if line is None:
            return 0
        value = solving.lambdify(line[0], line[1], "mpmath")
        sizes = []
        for point in ("0.4137", "1.2731", "0.1583", "0.8719", "3.4171", "-0.3719", "5.1379"):
            try:
                size = abs(mpmath.mpc(value(mpmath.mpf(point))))
            except Exception:
                continue
            if mpmath.isfinite(size):
                sizes.append(size)
        # A few points can lie where a root or logarithm has changed its branch.
        self.assertGreater(sum(size < 1e-9 for size in sizes), len(sizes) / 2, text)
        return 1

    def test_every_line_of_every_method_is_true(self):
        checked = 0
        for text in [f for f, _ in METHODS] + list(OLDER):
            with self.subTest(function=text):
                for step in derived(text)[1]:
                    checked += self.assert_line_is_true(step.get("text", ""))
        self.assertGreater(checked, 150)

    def test_a_method_from_the_course_is_shown(self):
        for text, key in METHODS:
            with self.subTest(function=text):
                self.assertIn(key, [step["key"] for step in derived(text)[1]])

    def test_a_nested_substitution_has_its_own_letter(self):
        for text in ("1/(1+tan(x))", "x/(x^4+2*x^2+5)", "sqrt(4-x^2)", "sin(sqrt(x))"):
            names = [
                step["text"].split(" = ")[0]
                for step in derived(text)[1]
                if step["key"] in ("step_substitution", "step_trig_substitution", "step_parts")
            ]
            with self.subTest(function=text):
                self.assertEqual(len(names), len(set(names)), names)

    def test_a_known_integral_needs_no_substitution(self):
        for text in ("exp(-x)", "tan(x)*sec(x)", "sinh(x)/(1+cosh(x))"):
            with self.subTest(function=text):
                self.assertLessEqual(len(derived(text)[1]), 5)

    def test_the_same_derivation_works_every_time(self):
        for _ in range(4):
            self.assertIsNotNone(derived("exp(x)*sin(x)"))

    def test_a_huge_power_is_left_alone(self):
        from lesson_rules import lesson_rule

        started = time.monotonic()
        self.assertIsNone(lesson_rule(evaluate_symbolic_function("x*(1-x)^2014/(1+x)"), x_sym))
        self.assertLess(time.monotonic() - started, 1)


class DefiniteTests(unittest.TestCase):
    def test_a_limit_where_the_integrand_or_f_is_not_defined(self):
        for func, lower, upper in (
            ("log(x)", "0", "1"),
            ("1/(2+cos(x))", "0", "pi"),
            ("1/sqrt(4-x^2)", "0", "2"),
        ):
            with self.subTest(function=func):
                keys = keys_of(record_for(func, lower, upper))
                self.assertIn("step_evaluate_limits", keys)
                self.assertTrue(set(keys) - ANSWER_ONLY)

    def test_an_antiderivative_that_jumps_is_split(self):
        record = record_for("1/(5+4*cos(x))", "0", "2*pi")
        keys = keys_of(record)
        self.assertIn("step_split_jump", keys)
        self.assertEqual(keys.count("step_evaluate_limits"), 2)
        self.assertIn(r"\frac{2 \pi}{3}", build_symbolic_steps(record)[-1]["latex"])

    def test_an_absolute_value_is_split_where_it_changes_sign(self):
        for func, lower, upper in (
            ("abs(x^2-1)", "0", "2"),
            ("abs(sin(x))", "0", "2*pi"),
            ("exp(-abs(x))", "-oo", "oo"),
        ):
            with self.subTest(function=func):
                self.assertIn("step_split_sign", keys_of(record_for(func, lower, upper)))

    def test_a_divergent_integral_has_a_reason(self):
        for func, lower, upper, limit in (
            ("1/x", "1", "oo", r"\lim_{x\to \infty}F(x)=\infty"),
            ("1/x", "0", "1", r"\lim_{x\to 0^{+}}F(x)=-\infty"),
            ("1/(x-1)", "0", "3", r"\lim_{x\to 1^{-}}F(x)=-\infty"),
            ("sin(x)", "0", "oo", "does not exist"),
            ("gamma(x)", "-1/2", "1", r"\lim_{x\to 0"),
        ):
            with self.subTest(function=func, lower=lower):
                (method, *_) = build_methods(record_for(func, lower, upper))
                self.assertEqual(method["label"], "Why it diverges")
                self.assertIn(limit, method["steps"][-1]["latex"])

    def test_a_cube_root_beside_a_square_root_has_its_steps(self):
        self.assertIn("step_substitution", keys_of(record_for("1/(sqrt(x)+x^(1/3))")))

    def test_a_meijer_function_gives_way_to_a_logarithm(self):
        record = record_for("1/((x+1)*(x+3))", "0", "oo")
        self.assertEqual(parse_expr(record["raw"]), solving.log(3) / 2)
        self.assertIn("step_evaluate_limits", keys_of(record))


class TextTests(unittest.TestCase):
    def test_the_text_version_reads_like_a_page(self):
        for arguments in (("x*exp(x)",), ("1/(5+4*cos(x))", "0", "2*pi"), ("1/x", "1", "oo")):
            text = build_steps_for_record(record_for(*arguments))
            with self.subTest(integral=arguments):
                self.assertIn("∫", text)
                for wrong in ("\\", "Integral(", "_"):
                    self.assertNotIn(wrong, text)


class TimeLimitTests(unittest.TestCase):
    def test_other_threads_are_not_stopped(self):
        finished = []

        def work():
            until, k = time.monotonic() + 0.5, 0
            while time.monotonic() < until:
                k += 1  # A new expression every time: SymPy remembers the old ones.
                solving.expand((x_sym + k) ** 3 * (x_sym - 2))
            finished.append(True)

        thread = threading.Thread(target=work)
        with time_limit(0.1) as limit:
            thread.start()
            until, k = time.monotonic() + 5, 0
            while time.monotonic() < until:
                k += 1
                solving.expand((x_sym - k) ** 3 * (x_sym - 5))
        thread.join()
        self.assertTrue(limit.reached)
        self.assertEqual(finished, [True])

    def test_an_endless_search_for_other_methods_ends(self):
        started = time.monotonic()
        teaching_steps.derive_methods(evaluate_symbolic_function("cot(x)*log(sin(x))"), x_sym)
        self.assertLess(time.monotonic() - started, 8)


if __name__ == "__main__":
    unittest.main()
