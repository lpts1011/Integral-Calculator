import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import giac_engine
from giac_engine import from_giac, giac_available, giac_integral, giac_integrate, run_giac, to_giac
from integration_engine import CalculationCancelled
from mpmath import mp
from parser_utils import evaluate_symbolic_function, x_sym
from real_roots import real_odd_roots
from symbolic_service import run_isolated

from solving import E, Float, Rational, erf, lambdify, pi, real_root, simplify, sqrt
from solving.parsing.solving_parser import parse_expr

ROOT = "(x^(1/3)-1)^(1/3)"

if os.name != "posix":
    # Giac and FriCAS are not offered on Windows, and these tests use shell scripts.
    raise unittest.SkipTest("Giac and FriCAS run on macOS and Linux only")


def setUpModule():
    # The first run after installing the wheel loads the libraries cold.
    giac_engine.warm_up_giac()


def _sleeping_program(folder):
    script = Path(folder) / "giac"
    pid_file = Path(folder) / "pid"
    script.write_text(f"#!/bin/sh\necho $$ > '{pid_file}'\nexec sleep 30\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script, pid_file


def _run_program(program):
    # Runs in the isolated worker, which has its own giac_engine module.
    with patch("giac_process.giac_program", return_value=Path(program)):
        return run_giac("1", timeout=30)


def _gone(pid, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


class GiacText(unittest.TestCase):
    def test_to_giac_uses_surd(self):
        self.assertIn(
            "surd(surd(x,3)-1,3)", to_giac(evaluate_symbolic_function(ROOT)).replace(" ", "")
        )
        self.assertIn(
            "1/surd(x,3)^2", to_giac(evaluate_symbolic_function("x^(-2/3)")).replace(" ", "")
        )
        self.assertEqual(to_giac(evaluate_symbolic_function("log(x)")), "ln(x)")

    def test_even_root_powers_are_grouped(self):
        # Giac reads a^b^c as a^(b^c), so the root is grouped before the power.
        x = evaluate_symbolic_function("x")
        self.assertEqual(to_giac(x ** Rational(3, 4)).replace(" ", ""), "((x)^(1/4))^3")
        self.assertEqual(to_giac(x ** Rational(-3, 4)).replace(" ", ""), "1/((x)^(1/4))^3")

    def test_real_root_form_back_to_surd(self):
        rewritten = "Abs(Abs(x)**(1/3)*sign(x) - 1)**(1/3)*sign(Abs(x)**(1/3)*sign(x) - 1)"
        text = to_giac(evaluate_symbolic_function(rewritten)).replace(" ", "")
        self.assertIn("surd(surd(x,3)-1,3)", text)
        self.assertNotIn("sign", text)
        square = to_giac(evaluate_symbolic_function("Abs(x)**(2/3)")).replace(" ", "")
        self.assertEqual(square, "surd(x,3)^2")
        inverse = to_giac(evaluate_symbolic_function("1/(Abs(x)**(1/3)*sign(x))")).replace(" ", "")
        self.assertNotIn("sign", inverse)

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
        # The app reads x^(1/3) as the real cube root.
        real = real_odd_roots(antiderivative, -0.7, 2)
        primitive = lambdify(x_sym, real, "mpmath")
        for point in (-0.7, 0.4, 2):
            expected = float(real_root(real_root(point, 3) - 1, 3))
            with mp.workdps(30):
                self.assertAlmostEqual(float(mp.diff(primitive, mp.mpf(point))), expected, 8)

    def test_antiderivative_reads_like_the_input(self):
        text = giac_integral(ROOT, "", "")
        for unwanted in ("Piecewise", "sign", "Abs"):
            self.assertNotIn(unwanted, text)
        self.assertIn("**(1/3)", text)
        self.assertLess(len(text), 200)

    def test_infinite_limit(self):
        value = from_giac(giac_integral("sqrt(x)*exp(-x)", "0", "inf"))
        self.assertEqual(simplify(value - sqrt(pi) / 2), 0)

    def test_decimal_limits_give_a_closed_form(self):
        form = giac_integral("sqrt(tan(x))", "0.1", "0.5")
        self.assertIsNotNone(form)
        self.assertFalse(parse_expr(form).has(Float))
        self.assertAlmostEqual(float(parse_expr(form).evalf()), 0.2190407530765168, places=12)

    def test_numeric_output_is_not_exact(self):
        with patch("giac_engine.run_giac", return_value="0.487495494399"):
            self.assertIsNone(giac_integral("sqrt(tan(x))", "0", "pi/4"))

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
            with patch("giac_process.giac_program", return_value=script):
                start = time.monotonic()
                # Starting the stand-in program takes 0.3-0.7 s here, so a 0.5 s
                # limit sometimes stopped it before it wrote its pid.
                self.assertIsNone(run_giac("1", timeout=1.5))
                self.assertLess(time.monotonic() - start, 3)
            pid = int(pid_file.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_cancel_kills_the_program(self):
        with tempfile.TemporaryDirectory() as folder:
            script, pid_file = _sleeping_program(folder)
            cancel = threading.Event()

            def cancel_when_started():
                # The program writes its pid first; a busy computer needs a while.
                end = time.monotonic() + 20
                while time.monotonic() < end and not pid_file.exists():
                    time.sleep(0.05)
                time.sleep(0.2)
                cancel.set()

            threading.Thread(target=cancel_when_started, daemon=True).start()
            with self.assertRaises(CalculationCancelled):
                run_isolated(_run_program, (str(script),), timeout=30, cancel=cancel)
            self.assertTrue(_gone(int(pid_file.read_text())))

    def test_leaves_no_files_in_the_working_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "giac"
            script.write_text("#!/bin/sh\ntouch session.tex\necho 1\n")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
            work = Path(folder) / "work"
            work.mkdir()
            here = os.getcwd()
            os.chdir(work)
            try:
                with patch("giac_process.giac_program", return_value=script):
                    self.assertEqual(run_giac("1"), "1")
            finally:
                os.chdir(here)
            self.assertEqual(os.listdir(work), [])

    def test_missing_program(self):
        with patch("giac_process.giac_program", return_value=None):
            self.assertFalse(giac_engine.giac_available())
            context = {"original_func": ROOT, "lower": "0", "upper": "1"}
            self.assertIsNone(giac_integrate(context))


class GiacWarmUp(unittest.TestCase):
    def test_warm_up_runs_giac_once_with_a_long_timeout(self):
        with patch("giac_engine.run_giac", return_value="1") as run:
            giac_engine.warm_up_giac()
        run.assert_called_once()
        self.assertGreaterEqual(run.call_args.kwargs["timeout"], 30)

    def test_app_warm_up_includes_giac(self):
        import qt_app

        with (
            patch("symbolic_service.warm_up"),
            patch("giac_engine.warm_up_giac") as giac,
        ):
            qt_app._warm_up_calculations()
        giac.assert_called_once()
