"""Both modes, from the source. The finished app has --self-test for the same."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from canvas_storage import CanvasStorage  # noqa: E402

ENVIRONMENT = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def run(*arguments, seconds=90):
    return subprocess.run(
        [sys.executable, *map(str, arguments)],
        capture_output=True,
        text=True,
        env=ENVIRONMENT,
        cwd=ROOT,
        timeout=seconds,
    )


class StorageTests(unittest.TestCase):
    def test_failed_save_can_be_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            blocked = Path(folder) / "blocked"
            blocked.touch()
            storage = CanvasStorage(blocked / "sheet.json")
            storage.note('studio-storage:["first", "value"]')
            self.assertTrue(storage.failed)
            storage.path = Path(folder) / "sheet.json"
            storage.note('studio-storage:["next", "new"]')
            self.assertFalse(storage.failed)
            self.assertEqual(CanvasStorage(storage.path).data["first"], "value")

    def test_the_sheet_of_studio_1_is_taken_over_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "canvas.json"
            path.write_text('{"integral-canvas": "old", "integral-canvas-history": "[1]"}')
            storage = CanvasStorage(path)
            self.assertEqual(storage.data["integral-studio:canvas"], "old")
            self.assertEqual(storage.data["integral-studio:canvas-history"], "[1]")
            storage.note('studio-storage:["integral-studio:canvas", "new"]')
            again = CanvasStorage(path).data
        self.assertEqual(again["integral-studio:canvas"], "new")
        self.assertEqual(again["integral-canvas"], "old")

    def test_a_damaged_file_and_other_messages_do_no_harm(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new" / "canvas.json"
            storage = CanvasStorage(path)
            self.assertFalse(storage.note("hello"))
            self.assertTrue(storage.note('studio-storage:["a", "</script>"]'))
            self.assertTrue(storage.note("studio-storage:{"))
            self.assertEqual(CanvasStorage(path).data, {"a": "</script>"})
            self.assertNotIn("</script>", CanvasStorage(path).script())
            for text in ("", "[1]", '{"a": 5}'):
                path.write_text(text)
                self.assertEqual(CanvasStorage(path).data, {})


class UpdateTests(unittest.TestCase):
    def test_versions(self):
        code = """
import integral_studio; integral_studio._prepare()
from studio_updates import latest, numbers
assert numbers("v1.10") > numbers("1.9") and numbers("1.6") == (1, 6)
assert numbers("beta") is None
assert latest(b'{"tag_name": "v1.7"}') == "1.7"
for answer in (b"", b"[]", b"{}", b'{"tag_name": 5}', b'{"tag_name": "<b>x"}', b"\\xff"):
    assert latest(answer) is None, answer
"""
        done = run("-c", code)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])


class StudioTests(unittest.TestCase):
    def test_both_modes_calculate_and_keep_their_contents(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.json"
            done = run("integral_studio.py", "--self-test", report)
            found = json.loads(report.read_text())
        self.assertTrue(found["passed"], found.get("error"))
        self.assertEqual(done.returncode, 0)
        self.assertEqual(found["integral_comparison"], ["100"] * 4)
        self.assertEqual(found["canvas_critical"], "100")
        self.assertIn("Si", found["canvas_oscillatory"])
        self.assertIn("0.333333333333", found["canvas_fallback"])
        self.assertEqual(found["parameter_limit"], "125/2")
        self.assertTrue(found["draft_restored"])
        self.assertEqual(found["exchange"], "5/3")
        self.assertEqual(found["canvas_menus"], 11)
        self.assertTrue(found["rust_graph"])
        self.assertEqual(found["canvas_engines"], "SymPy, Rubi rules, FriCAS, Giac")

    def test_the_mode_and_the_sheet_come_back_after_a_quick_quit(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder) / "settings.ini"
            first = run("tests/session.py", settings, "write").stdout.split()
            self.assertIn("geometry", settings.read_text())
            second = run("tests/session.py", settings, "read").stdout.split()
        self.assertEqual(first, ["1", '["y=x^2",""]'])
        self.assertEqual(second, ["1", '["","y=x^3"]'])

    def test_the_history_of_integral_outlasts_reset_and_quitting(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder) / "settings.ini"
            first = json.loads(run("tests/history.py", settings, "write").stdout)
            second = json.loads(run("tests/history.py", settings, "read").stdout)
            # A damaged file is no reason not to start.
            (Path(folder) / "integral-history.json").write_text('{"version": 1, "records": [5')
            third = json.loads(run("tests/history.py", settings, "read").stdout)
        self.assertEqual(len(first["rows"]), 2)
        self.assertIn("1/3", first["rows"][0])
        self.assertIn("FriCAS agrees", first["rows"][0])
        self.assertEqual(second["rows"], first["rows"])
        self.assertEqual(second["refilled"], ["x^2", "0", "1", "1/3"])
        self.assertGreater(second["steps"], 1)
        self.assertEqual(second["cleared"], 0)
        self.assertEqual(third["rows"], [])

    def test_graph_files_history_reset_and_steps(self):
        with tempfile.TemporaryDirectory() as folder:
            done = run("tests/desk.py", folder)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            found = json.loads(done.stdout.splitlines()[-1])
        self.assertEqual(found["readout"], "x = 0.5   f(x) = 0.125")
        self.assertEqual(found["files"]["a.png"][1:4], "PNG")
        self.assertEqual(found["files"]["b.svg"], "<?xml")
        self.assertEqual(found["files"]["c.pdf"], "%PDF-")
        self.assertEqual(found["saved"], 2)
        self.assertEqual(found["restored"], ["x^7", "0", "3"])
        self.assertRegex(found["steps"], r"(?s)^Indefinite: .*1\. Set up the integral\n.*\\int")
        self.assertEqual(found["copies"], ["Exact answer", "LaTeX", "All steps"])

    def test_no_engine_is_left_behind(self):
        found = subprocess.run(["pgrep", "-f", "integral_studio.py --engine-worker"])
        self.assertEqual(found.returncode, 1)


if __name__ == "__main__":
    unittest.main()
