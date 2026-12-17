import os
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import fricas_session
from integration_engine import CalculationCancelled

NEEDS_FRICAS = unittest.skipUnless(fricas_session.fricas_command(), "FriCAS is unavailable")

if os.name != "posix":
    # Giac and FriCAS are not offered on Windows, and these tests use shell scripts.
    raise unittest.SkipTest("Giac and FriCAS run on macOS and Linux only")


def _gone(pid, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        # A killed child stays a zombie until it is reaped; that counts as gone.
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True
        ).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.05)
    return False


@NEEDS_FRICAS
class FriCASSessionTests(unittest.TestCase):
    def setUp(self):
        self.session = fricas_session.FriCASSession()
        self.addCleanup(self.session.stop)

    def test_answers_two_requests_in_one_process(self):
        self.assertIn("exp(x)", self.session.evaluate(["integrate(x^2*exp(x),x)"]))
        pid = self.session.pid
        self.assertIn("atan(x)", self.session.evaluate(["integrate(1/(1+x^2),x)"]))
        self.assertEqual(self.session.pid, pid)

    def test_warm_requests_are_fast(self):
        self.session.evaluate(["integrate(x*cos(x),x)"])
        times = []
        for _ in range(5):
            start = time.perf_counter()
            self.assertIsNotNone(self.session.evaluate(["integrate(x*sin(x),x)"]))
            times.append(time.perf_counter() - start)
        self.assertLess(statistics.median(times), 0.5)

    def test_failed_answer_is_none_and_session_survives(self):
        self.assertIsNone(self.session.evaluate(["integrate(sqrt(tan(x)), x=0..%pi/4)"]))
        pid = self.session.pid
        self.assertIn("x^2", self.session.evaluate(["integrate(2*x,x)"]))
        self.assertEqual(self.session.pid, pid)

    def test_cancel_stops_the_process_and_next_request_restarts(self):
        self.session.evaluate(["1"])
        pid = self.session.pid
        cancel = threading.Event()
        threading.Timer(0.3, cancel.set).start()
        with self.assertRaises(CalculationCancelled):
            self.session.evaluate([")lisp (sleep 5)", "1"], cancel=cancel)
        self.assertTrue(_gone(pid, 2))
        self.assertIn("x^2", self.session.evaluate(["integrate(2*x,x)"]))
        self.assertNotEqual(self.session.pid, pid)

    def test_timeout_raises_and_restarts(self):
        self.session.evaluate(["1"])
        pid = self.session.pid
        with self.assertRaises(TimeoutError):
            self.session.evaluate([")lisp (sleep 5)", "1"], timeout=0.5)
        self.assertTrue(_gone(pid, 2))
        self.assertIn("x^2", self.session.evaluate(["integrate(2*x,x)"]))

    def test_a_killed_process_is_replaced(self):
        self.session.evaluate(["1"])
        pid = self.session.pid
        os.killpg(pid, signal.SIGKILL)
        self.assertTrue(_gone(pid, 2))
        self.assertIn("x^2", self.session.evaluate(["integrate(2*x,x)"]))
        self.assertNotEqual(self.session.pid, pid)

    def test_twenty_requests_do_not_interfere(self):
        for k in range(1, 21):
            with self.subTest(k=k):
                answer = self.session.evaluate([f"integrate(x^{k},x)"]).replace(" ", "")
                self.assertIn(f"x^{k + 1}", answer)
                self.assertIn(str(k + 1), answer)

    def test_fricas_exits_when_the_app_is_killed(self):
        script = (
            "import os, signal, sys\n"
            f"sys.path.insert(0, {str(Path(fricas_session.__file__).parent)!r})\n"
            "import fricas_session\n"
            "s = fricas_session.default_session()\n"
            "s.evaluate(['1'])\n"
            "print(s.pid, flush=True)\n"
            "os.kill(os.getpid(), signal.SIGKILL)\n"
        )
        child = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=60
        )
        pid = int(child.stdout.split()[0])
        self.assertTrue(_gone(pid, 5))

    def test_busy_fricas_dies_with_the_app(self):
        # FriCAS reads its input only between commands, so a busy one used to
        # outlive a killed app until its work was done.
        script = (
            "import os, signal, sys, threading, time\n"
            f"sys.path.insert(0, {str(Path(fricas_session.__file__).parent)!r})\n"
            "import fricas_session\n"
            "s = fricas_session.default_session()\n"
            "s.evaluate(['1'])\n"
            "print(s.pid, flush=True)\n"
            "threading.Thread(target=lambda: s.evaluate([')lisp (sleep 60)', '1'], timeout=90), daemon=True).start()\n"
            "time.sleep(1)\n"
            "os.kill(os.getpid(), signal.SIGKILL)\n"
        )
        child = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=60
        )
        pid = int(child.stdout.split()[0])
        self.assertTrue(_gone(pid, 5))


class FriCASRuntimeLookupTests(unittest.TestCase):
    def test_bundled_runtime_is_found_first_when_frozen(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "fricas-runtime"
            program = runtime / "sage_wheels/lib/fricas/target/x/bin/FRICASsys"
            program.parent.mkdir(parents=True)
            program.write_text("")
            (runtime / "sage_wheels/lib/ecl-1").mkdir(parents=True)
            (runtime / "sage_wheels/lib/ecl-1/cmp.fas").write_text("")
            (runtime / "passagemath_fricas/.dylibs").mkdir(parents=True)
            with (
                patch.dict(os.environ, {}, clear=False) as env,
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", folder, create=True),
            ):
                env.pop("INTEGRAL_CALCULATOR_FRICAS_RUNTIME", None)
                command = fricas_session.fricas_command()
        self.assertTrue(
            command[0][0].endswith("fricas-runtime/sage_wheels/lib/fricas/target/x/bin/FRICASsys")
        )


def _fake_runtime(folder, program_text="#!/bin/sh\ncat > /dev/null\necho 'Value = 3'\n"):
    runtime = Path(folder) / "fricas-runtime"
    target = runtime / "sage_wheels/lib/fricas/target/x"
    (target / "bin").mkdir(parents=True)
    (target / "algebra").mkdir()
    program = target / "bin/FRICASsys"
    program.write_text(program_text)
    program.chmod(0o755)
    (runtime / "sage_wheels/lib/ecl-1").mkdir(parents=True)
    (runtime / "sage_wheels/lib/ecl-1/cmp.fas").write_text("")
    (runtime / "passagemath_fricas/.dylibs").mkdir(parents=True)
    return runtime


class FriCASBundleLookupTests(unittest.TestCase):
    def test_runtime_in_the_app_resources_is_found_when_frozen(self):
        with tempfile.TemporaryDirectory() as folder:
            contents = Path(folder) / "App.app/Contents"
            (contents / "MacOS").mkdir(parents=True)
            runtime = _fake_runtime(contents / "Resources")
            with (
                patch.dict(os.environ, {}, clear=False) as env,
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(contents / "Frameworks"), create=True),
                patch.object(sys, "executable", str(contents / "MacOS/App")),
            ):
                env.pop("INTEGRAL_CALCULATOR_FRICAS_RUNTIME", None)
                command = fricas_session.fricas_command()
            self.assertEqual(
                Path(command[0][0]).resolve(),
                (runtime / "sage_wheels/lib/fricas/target/x/bin/FRICASsys").resolve(),
            )


class FriCASPreloadTests(unittest.TestCase):
    def test_preload_runs_once_and_leaves_a_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "stdin.txt"
            runtime = _fake_runtime(folder, f"#!/bin/sh\ncat > '{log}'\necho 'Value = 3'\n")
            marks = Path(folder) / "marks"
            with patch.dict(os.environ, {"INTEGRAL_CALCULATOR_FRICAS_RUNTIME": str(runtime)}):
                self.assertTrue(fricas_session.preload_modules(marks))
                sent = log.read_text()
                self.assertIn("algebra/*.fas", sent)
                self.assertIn("(load f", sent)
                self.assertEqual(len(list(marks.iterdir())), 1)
                log.unlink()
                self.assertTrue(fricas_session.preload_modules(marks))
                self.assertFalse(log.exists())

    def test_failed_preload_leaves_no_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = _fake_runtime(folder, "#!/bin/sh\ncat > /dev/null\nexit 3\n")
            marks = Path(folder) / "marks"
            with patch.dict(os.environ, {"INTEGRAL_CALCULATOR_FRICAS_RUNTIME": str(runtime)}):
                self.assertFalse(fricas_session.preload_modules(marks))
            self.assertFalse(marks.exists() and any(marks.iterdir()))

    def test_preload_dies_with_the_app(self):
        with tempfile.TemporaryDirectory() as folder:
            pid_file = Path(folder) / "pid"
            runtime = _fake_runtime(folder, f"#!/bin/sh\necho $$ > '{pid_file}'\nexec sleep 60\n")
            script = (
                "import os, signal, sys, threading, time\n"
                f"sys.path.insert(0, {str(Path(fricas_session.__file__).parent)!r})\n"
                f"os.environ['INTEGRAL_CALCULATOR_FRICAS_RUNTIME'] = {str(runtime)!r}\n"
                "import fricas_session\n"
                f"threading.Thread(target=fricas_session.preload_modules, args=({folder!r},), daemon=True).start()\n"
                "time.sleep(1.5)\n"
                "os.kill(os.getpid(), signal.SIGKILL)\n"
            )
            subprocess.run([sys.executable, "-c", script], timeout=60)
            pid = int(pid_file.read_text())
            self.assertTrue(_gone(pid, 5))

    def test_no_preload_without_fricas(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("fricas_session.fricas_command", return_value=None),
        ):
            self.assertFalse(fricas_session.preload_modules(Path(folder)))


if __name__ == "__main__":
    unittest.main()
