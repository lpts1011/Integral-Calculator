"""Only the exact arithmetic subset of the reader may enter the Rust grid."""

import unittest

from grid_program import grid_program
from line_reader import read_lines


class GridTests(unittest.TestCase):
    def test_no_algebraic_cancellation(self):
        self.assertEqual(grid_program("Math.pow(Math.sqrt(x), 2)"), ("x", "sqrt", "square"))
        self.assertEqual(grid_program("(x/(3*U.a))"), ("x", 3, "$a", "*", "/"))

    def test_reader_uses_parameters_and_rounding_rule(self):
        results = read_lines(
            [dict(id=i, latex=t, ascii=t) for i, t in enumerate(["a=2", "x^2+y^2=a"])]
        )
        self.assertEqual(
            results[1]["grid"], ["x", "square", "y", "square", "+", "$a", "difference"]
        )

    def test_scalar_fallback(self):
        for expr in ("U.f(x)", "S.finite(x,()=>x)", "S.pow(x,0.5)", "Math.pow(x,3)", "x" * 2000):
            self.assertIsNone(grid_program(expr))
