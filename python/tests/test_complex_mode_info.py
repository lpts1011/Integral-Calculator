"""What complex mode tells the user about engines, methods and step sizes, and the rule shapes."""

import math
import unittest

import complex_mode_info as info
from calculation import NUMERICAL_METHODS
from engine_choice import SYMBOLIC_ENGINES


class TextTests(unittest.TestCase):
    def test_every_engine_has_a_short_strength_and_a_description(self):
        self.assertEqual(
            {e: info.ENGINE_INFO[e][0] for e in SYMBOLIC_ENGINES},
            {
                "sympy": "General purpose · steps",
                "rubi": "Textbook rules · full derivation",
                "fricas": "Best antiderivatives · no steps",
                "giac": "Fast, broad · no steps",
            },
        )
        for engine in SYMBOLIC_ENGINES:
            with self.subTest(engine=engine):
                self.assertGreater(len(info.ENGINE_INFO[engine][1]), 30)

    def test_every_method_has_a_formula_and_an_error_note(self):
        for method in NUMERICAL_METHODS:
            with self.subTest(method=method):
                formula, error = info.METHOD_INFO[method]
                self.assertTrue(formula and error)
        self.assertIn("Δx⁴", info.METHOD_INFO["Simpson"][1])
        self.assertIn("Δx²", info.METHOD_INFO["Trapezoidal"][1])
        self.assertIn("midpoint", info.METHOD_INFO["Rectangle"][0])


class PreviewTests(unittest.TestCase):
    def test_step_gives_the_number_of_subintervals(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "0", "1", "0.1"), "n = 10 subintervals, Δx = 0.1"
        )

    def test_simpson_rounds_up_to_an_even_n(self):
        self.assertEqual(
            info.step_preview("Simpson", "0", "1", "0.2"),
            "n = 6 subintervals (Simpson needs an even n), Δx = 0.166667",
        )

    def test_simpson_three_eighths_needs_a_multiple_of_three(self):
        self.assertEqual(
            info.step_preview("Simpson 3/8", "0", "1", "0.25"),
            "n = 6 subintervals (Simpson 3/8 needs a multiple of 3), Δx = 0.166667",
        )

    def test_monte_carlo_samples(self):
        self.assertEqual(info.step_preview("Monte Carlo", "0", "1", "0.001"), "20000 samples")
        self.assertEqual(info.step_preview("Monte Carlo", "0", "1", "0.5"), "4000 samples")

    def test_empty_step_shows_the_default(self):
        self.assertEqual(
            info.step_preview("Simpson", "0", "pi", ""),
            "Default: n = 2000 subintervals, Δx = 0.0015708",
        )
        self.assertEqual(info.step_preview("Monte Carlo", "0", "1", ""), "Default: 8000 samples")

    def test_limits_written_as_expressions_and_reversed(self):
        self.assertEqual(
            info.step_preview("Rectangle", "2*pi", "0", "pi"), "n = 2 subintervals, Δx = 3.14159"
        )

    def test_incomplete_or_bad_input(self):
        self.assertEqual(info.step_preview("Simpson", "", "1", "0.1"), "")
        self.assertEqual(info.step_preview("Simpson", "0", "inf", "0.1"), "")
        self.assertEqual(
            info.step_preview("Simpson", "0", "1", "-1"), "Step size must be a positive number"
        )
        self.assertEqual(
            info.step_preview("Simpson", "0", "1", "abc"), "Step size must be a positive number"
        )

    def test_adaptive_methods_have_no_preview(self):
        self.assertEqual(info.step_preview("Romberg", "0", "1", "0.1"), "")


class ShapeTests(unittest.TestCase):
    def segment(self, lower, upper, n):
        return {"lower": lower, "upper": upper, "diagnostics": {"parameters": {"intervals": n}}}

    def area(self, polygon):
        xs, ys = polygon
        return 0.5 * sum(xs[i] * ys[i + 1] - xs[i + 1] * ys[i] for i in range(len(xs) - 1))

    def test_midpoint_rectangles(self):
        shapes = info.rule_shapes("x**2", "Rectangle", [self.segment(0.0, 1.0, 4)])
        self.assertEqual(len(shapes.polygons), 4)
        self.assertEqual([round(x, 3) for x in shapes.points[0]], [0.125, 0.375, 0.625, 0.875])
        total = sum(abs(self.area(p)) for p in shapes.polygons)
        self.assertAlmostEqual(total, sum(0.25 * m * m for m in (0.125, 0.375, 0.625, 0.875)))

    def test_trapezoids(self):
        shapes = info.rule_shapes("x", "Trapezoidal", [self.segment(0.0, 2.0, 2)])
        self.assertEqual(len(shapes.polygons), 2)
        self.assertAlmostEqual(sum(abs(self.area(p)) for p in shapes.polygons), 2.0)
        self.assertEqual(list(shapes.points[0]), [0.0, 1.0, 2.0])

    def test_simpson_parabolas_follow_a_quadratic_exactly(self):
        shapes = info.rule_shapes("x**2", "Simpson", [self.segment(0.0, 2.0, 4)])
        self.assertEqual(len(shapes.polygons), 2)  # one parabola per pair of subintervals
        self.assertAlmostEqual(sum(abs(self.area(p)) for p in shapes.polygons), 8 / 3, places=3)

    def test_simpson_three_eighths_uses_cubic_pieces(self):
        shapes = info.rule_shapes("x**3", "Simpson 3/8", [self.segment(0.0, 1.0, 3)])
        self.assertEqual(len(shapes.polygons), 1)
        self.assertAlmostEqual(abs(self.area(shapes.polygons[0])), 0.25, places=3)

    def test_each_segment_is_drawn(self):
        shapes = info.rule_shapes(
            "abs(x)", "Trapezoidal", [self.segment(-1.0, 0.0, 2), self.segment(0.0, 1.0, 3)]
        )
        self.assertEqual(len(shapes.polygons), 5)

    def test_too_many_subintervals_are_not_drawn(self):
        self.assertEqual(info.MAX_DRAWN_PANELS, 60)
        shapes = info.rule_shapes("x", "Trapezoidal", [self.segment(0.0, 1.0, 61)])
        self.assertEqual(shapes.polygons, [])
        self.assertEqual(shapes.note, "n = 61: too many subintervals to draw")

    def test_methods_without_fixed_pieces_draw_nothing(self):
        for method in ("Monte Carlo", "Romberg", "Adaptive Gauss-Kronrod"):
            with self.subTest(method=method):
                self.assertIsNone(info.rule_shapes("x", method, [self.segment(0.0, 1.0, 4)]))

    def test_values_that_cannot_be_evaluated_are_skipped(self):
        shapes = info.rule_shapes("1/x", "Trapezoidal", [self.segment(0.0, 1.0, 4)])
        self.assertEqual(len(shapes.polygons), 3)
        for _xs, ys in shapes.polygons:
            self.assertTrue(all(math.isfinite(y) for y in ys))


class RankingTests(unittest.TestCase):
    def row(self, method, error, time, status="ok", actual=None):
        return {
            "method": method,
            "result": 1.0,
            "error": error,
            "actual_error": actual,
            "reference": 1.0,
            "time": time,
            "status": status,
        }

    def test_sorted_by_actual_error_with_the_best_marked(self):
        rows = [
            self.row("Trapezoidal", 1e-4, 0.001, actual=2e-4),
            self.row("Simpson", 1e-9, 0.002, actual=1e-10),
            self.row("Monte Carlo", 1e-2, 0.0005, actual=3e-3),
            self.row("Romberg", None, 0.01, status="failed"),
        ]
        ranked = info.rank_comparison(rows)
        self.assertEqual(
            [(row["method"], note) for row, note in ranked],
            [
                ("Simpson", "★ Most accurate"),
                ("Trapezoidal", ""),
                ("Monte Carlo", "⚡ Fastest"),
                ("Romberg", ""),
            ],
        )

    def test_error_estimate_when_no_exact_value_is_known(self):
        rows = [self.row("A", 1e-3, 0.002), self.row("B", 1e-6, 0.001)]
        ranked = info.rank_comparison(rows)
        self.assertEqual(ranked, [(rows[0], ""), (rows[1], "⚡ Fastest")])
        rows[0]["actual_error"] = 0.01
        self.assertEqual(info.rank_comparison(rows), ranked)
        rows[1]["actual_error"] = 0.001
        rows[1]["reference"] = 2
        self.assertEqual(info.rank_comparison(rows), ranked)


PIECEWISE = "Piecewise((x, x < 0), (x**2 + 1, True))"


class SplitIntervalTests(unittest.TestCase):
    """Review finding 1: the engine splits at formula changes and uses Δx on each piece."""

    def test_each_piece_gets_its_own_subintervals(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "-1", "1", "0.4", PIECEWISE),
            "n = 3 + 3 = 6 subintervals in 2 pieces (split where the formula changes)",
        )

    def test_defaults_apply_to_each_piece(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "-1", "1", "", PIECEWISE),
            "Default: n = 2000 + 2000 = 4000 subintervals in 2 pieces (split where the formula changes)",
        )

    def test_monte_carlo_samples_add_up(self):
        self.assertEqual(
            info.step_preview("Monte Carlo", "-1", "1", "0.01", PIECEWISE),
            "8000 samples in 2 pieces (split where the formula changes)",
        )

    def test_a_function_without_breakpoints_reads_as_before(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "0", "1", "0.1", "x**2"),
            "n = 10 subintervals, Δx = 0.1",
        )

    def test_a_function_that_cannot_be_read_falls_back_to_one_interval(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "0", "1", "0.1", "sin("),
            "n = 10 subintervals, Δx = 0.1",
        )


class BudgetPreviewTests(unittest.TestCase):
    """The preview warns before a step size exceeds the evaluation limit."""

    def test_too_small_a_step_is_flagged(self):
        self.assertEqual(
            info.step_preview("Trapezoidal", "0", "1", "1e-6"),
            "n = 1000000 subintervals, Δx = 1e-06 · Too many: the limit is 200000 evaluations",
        )

    def test_monte_carlo_too(self):
        self.assertTrue(
            info.step_preview("Monte Carlo", "0", "1", "1e-5").endswith(
                "· Too many: the limit is 200000 evaluations"
            )
        )

    def test_a_step_within_the_limit_has_no_warning(self):
        self.assertNotIn("Too many", info.step_preview("Trapezoidal", "0", "1", "1e-5"))


class JumpShapeTests(unittest.TestCase):
    """Review finding 3: at a jump each piece uses its own side's value, as the engine does."""

    def segments(self):
        def segment(lower, upper, n):
            return {"lower": lower, "upper": upper, "diagnostics": {"parameters": {"intervals": n}}}

        return [segment(-1.0, 0.0, 2), segment(0.0, 1.0, 2)]

    def area(self, shapes):
        total = 0.0
        for xs, ys in shapes.polygons:
            total += abs(
                0.5 * sum(xs[i] * ys[i + 1] - xs[i + 1] * ys[i] for i in range(len(xs) - 1))
            )
        return total

    def test_trapezoids_at_a_jump_match_the_computed_value(self):
        shapes = info.rule_shapes(
            "Piecewise((0, x < 0), (1, True))", "Trapezoidal", self.segments()
        )
        self.assertAlmostEqual(self.area(shapes), 1.0, places=9)

    def test_simpson_at_a_jump_matches_the_computed_value(self):
        shapes = info.rule_shapes("Piecewise((0, x < 0), (1, True))", "Simpson", self.segments())
        self.assertAlmostEqual(self.area(shapes), 1.0, places=3)


if __name__ == "__main__":
    unittest.main()
