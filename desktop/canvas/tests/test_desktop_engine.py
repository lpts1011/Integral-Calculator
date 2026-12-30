"""Integral Calculator's engine behind the server: answers, refusals and tidying up."""

import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import desktop_engine  # noqa: E402
import serve  # noqa: E402


def running(pid: int) -> bool:
    return subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0


class ProcessTests(unittest.TestCase):
    def test_stop_closes_both_pipes(self):
        worker = desktop_engine._Process(
            [sys.executable, "-c", "import time; time.sleep(30)"], os.environ.copy()
        )
        worker.stop()
        self.assertTrue(worker.process.stdin.closed)
        self.assertTrue(worker.process.stdout.closed)
        self.assertTrue(worker.ended)

    def test_worker_exit_closes_output_before_cleanup(self):
        worker = desktop_engine._Process([sys.executable, "-c", "pass"], os.environ.copy())
        self.addCleanup(worker.stop)
        with worker.changed:
            self.assertTrue(worker.changed.wait_for(lambda: worker.ended, timeout=5))
        self.assertTrue(worker.process.stdout.closed)


@unittest.skipUnless(desktop_engine._home(), "Integral Calculator is not on this computer")
class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve.Server(("127.0.0.1", 0), serve.Handler)
        cls.address = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.id = cls.post("start", {})[1]["id"]

    @classmethod
    def tearDownClass(cls):
        serve.desktop.stop_all()
        cls.server.shutdown()
        cls.server.server_close()

    @classmethod
    def post(cls, action, body, **headers):
        kind = {"Content-Type": "application/json", "Origin": cls.address, **headers}
        request = urllib.request.Request(
            f"{cls.address}/desktop/{action}", json.dumps(body).encode(), kind
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                return reply.status, json.load(reply)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def call(self, name, *args):
        status, answer = self.post("call", {"id": self.id, "name": name, "args": args})
        self.assertEqual(status, 200)
        return answer.get("value", answer)

    def solve(self, function, lower="", upper="", **more):
        request = {"function": function, "lower": lower, "upper": upper, "variable": "x", **more}
        started = self.call("start", request)
        return started, self.call("exact", started["context"], started["path"])

    def test_all_four_engines_are_there(self):
        self.assertEqual(
            [engine["id"] for engine in self.call("engines")], ["sympy", "rubi", "fricas", "giac"]
        )

    def test_answers_that_need_the_desktop_engines(self):
        _, result = self.solve("sqrt(tan(x))")
        self.assertIn("log", result["model"]["exact"]["latex"])
        self.assertTrue(result["antiderivative"])
        _, result = self.solve("1/x", "-1", "1")
        self.assertEqual(result["model"]["result"]["text_key"], "divergent")
        self.assertEqual(result["model"]["principal_value"]["latex"], "0")

    def test_one_chosen_engine(self):
        for engine in ("sympy", "fricas", "giac"):
            with self.subTest(engine):
                _, result = self.solve("1/(x^4+1)", engine=engine)
                self.assertEqual(result["model"]["exact"]["note_key"], "engine_note")
        _, result = self.solve("sin(x)/ln(x)", engine="giac")
        self.assertEqual(result["model"]["exact"]["text_key"], "engine_no_form")

    def test_fricas_checks_the_result(self):
        started, _ = self.solve("x^2", "0", "1")
        said = self.call("check_with_fricas", started["context"])
        self.assertEqual((said["state"], said["fills"]), ("agrees", False))

    def test_the_engines_are_compared(self):
        started = self.call(
            "start", {"function": "x*e^x", "lower": "0", "upper": "1", "variable": "x"}
        )
        table = self.call("compare", started["context"], started["path"])
        self.assertEqual(len(table["rows"]), 4)
        self.assertIn("4 engines agree", table["summary"])

    def test_other_pages_are_refused(self):
        body = {"id": self.id, "name": "ping", "args": []}
        for headers in (
            {"Origin": "https://example.com"},
            {"Origin": "null"},
            {"Host": "example.com"},
            {"Content-Type": "text/plain"},
        ):
            with self.subTest(headers):
                self.assertEqual(self.post("call", body, **headers)[0], 403)
        self.assertEqual(self.post("call", body)[0], 200)

    def test_only_named_functions_can_be_called(self):
        for name in ("__import__", "eval", "", None):
            status, _ = self.post("call", {"id": self.id, "name": name, "args": []})
            self.assertEqual(status, 400)
        self.assertEqual(self.post("call", {"id": "x", "name": "ping", "args": []})[0], 410)

    def test_a_stopped_process_is_gone_at_once_even_while_it_works(self):
        name = self.post("start", {})[1]["id"]
        process = serve.desktop.processes[name].process
        self.post("call", {"id": name, "name": "ping", "args": []})
        started = self.post(
            "call",
            {
                "id": name,
                "name": "start",
                "args": [{"function": "x^x", "lower": "0", "upper": "1", "variable": "x"}],
            },
        )[1]["value"]
        answers = []
        body = {"id": name, "name": "exact", "args": [started["context"], started["path"]]}
        waiting = threading.Thread(target=lambda: answers.append(self.post("call", body)))
        waiting.start()
        time.sleep(0.3)
        self.post("stop", {"id": name})
        waiting.join(5)
        self.assertEqual(answers[0][0], 410)
        self.assertFalse(running(process.pid))

    def test_forgotten_processes_are_ended(self):
        engine = desktop_engine.DesktopEngine()
        with (
            mock.patch.object(desktop_engine, "FORGOTTEN_SECONDS", -1),
            mock.patch.object(desktop_engine.time, "sleep", lambda _: threading.Event().wait(0.2)),
        ):
            self.assertTrue(engine.available())
            engine.start()
            end = time.monotonic() + 5
            while engine.processes and time.monotonic() < end:
                threading.Event().wait(0.1)
            self.assertEqual(engine.processes, {})

    def test_a_worker_ends_with_its_server(self):
        code = (
            f"import sys; sys.path.insert(0, {str(ROOT)!r}); import desktop_engine as d\n"
            "e = d.DesktopEngine(); e.available(); n = e.start(); e.call(n, 'ping', [])\n"
            "print(e.processes[n].process.pid, flush=True); import os; os._exit(1)"
        )
        environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        done = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, env=environment
        )
        pid = int(done.stdout)
        end = time.monotonic() + 5
        while running(pid) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertFalse(running(pid))


class WithoutTheDesktopVersion(unittest.TestCase):
    def test_the_reason_is_given(self):
        with mock.patch.dict(os.environ, {"INTEGRAL_CALCULATOR_HOME": "/nowhere"}):
            engine = desktop_engine.DesktopEngine()
            self.assertFalse(engine.available())
            self.assertIn("not found", engine.reason)


if __name__ == "__main__":
    unittest.main()
