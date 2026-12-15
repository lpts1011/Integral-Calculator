import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import giac_engine
from giac_engine import from_giac, giac_available, giac_integral, giac_integrate, run_giac, to_giac
from mpmath import mp
from parser_utils import evaluate_symbolic_function, x_sym

from solving import E, erf, lambdify, pi, real_root, simplify, sqrt

ROOT = "(x^(1/3)-1)^(1/3)"


class GiacText(unittest.TestCase):
    def test_to_giac_uses_surd(self):
        self.assertIn(
            "surd(surd(x,3)-1,3)", to_giac(evaluate_symbolic_function(ROOT)).replace(" ", "")
        )
        self.assertIn(
            "1/surd(x,3)^2", to_giac(evaluate_symbolic_function("x^(-2/3)")).replace(" ", "")
        )
        self.assertEqual(to_giac(evaluate_symbolic_function("log(x)")), "ln(x)")

    def test_from_giac_maps_names(self):
        self.assertEqual(from_giac("-99/70*surd(2,3)"), -99 * real_root(2, 3) / 70)
        self.assertEqual(simplify(from_giac("1/2*sqrt(pi)*erf(1)") - sqrt(pi) * erf(1) / 2), 0)
        self.assertEqual(from_giac("e^2"), E**2)

    def test_unparseable_output(self):
        for text in ["undef", "?", "integrate(f(x),x,0,1)", "foo bar (", ""]:
            with self.subTest(text=text):
                self.assertIsNone(from_giac(text))


@unittest.skipUnless(giac_available(), "Giac is not installed")
class GiacAnswers(unittest.TestCase):
    def test_known_answers(self):
        self.assertEqual(
            simplify(from_giac(giac_integral(ROOT, "-1", "1")) + 99 * real_root(2, 3) / 70), 0
        )
        value = from_giac(giac_integral("sqrt(tan(x))", "0", "pi/4"))
        self.assertAlmostEqual(float(value), 0.4874954944, places=9)

        antiderivative = from_giac(giac_integral(ROOT, "", ""))
        self.assertIsNotNone(antiderivative)
        primitive = lambdify(x_sym, antiderivative, "mpmath")
        for point in (-0.7, 0.4, 2):
            expected = float(real_root(real_root(point, 3) - 1, 3))
            with mp.workdps(30):
                self.assertAlmostEqual(float(mp.diff(primitive, mp.mpf(point))), expected, 8)

    def test_infinite_limit(self):
        value = from_giac(giac_integral("sqrt(x)*exp(-x)", "0", "inf"))
        self.assertEqual(simplify(value - sqrt(pi) / 2), 0)

    def test_rejects_wrong_value(self):
        for wrong in ["81/280+81*i*sqrt(3)/280", "1/2"]:
            with self.subTest(wrong=wrong), patch("giac_engine.run_giac", return_value=wrong):
                self.assertIsNone(giac_integral(ROOT, "0", "1"))

    def test_rejects_wrong_antiderivative(self):
        with patch("giac_engine.run_giac", return_value="x^2"):
            self.assertIsNone(giac_integral(ROOT, "", ""))


class GiacProcess(unittest.TestCase):
    def test_hung_program_is_killed(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "giac"
            pid_file = Path(folder) / "pid"
            script.write_text(f"#!/bin/sh\necho $$ > '{pid_file}'\nexec sleep 30\n")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
            with patch("giac_engine.giac_program", return_value=script):
                start = time.monotonic()
                self.assertIsNone(run_giac("1", timeout=0.5))
                self.assertLess(time.monotonic() - start, 2)
            pid = int(pid_file.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_missing_program(self):
        with patch("giac_engine.giac_program", return_value=None):
            self.assertFalse(giac_engine.giac_available())
            context = {"giac_func": ROOT, "lower": "0", "upper": "1"}
            self.assertIsNone(giac_integrate(context))
