import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PYTHON_DIR = Path(__file__).resolve().parent.parent
ROOT = PYTHON_DIR.parent
BUILD = ROOT / "web" / "build.py"

SITE_FILES = (
    "index.html",
    "app.js",
    "worker.js",
    "style.css",
    "sw.js",
    "manifest.webmanifest",
    "theme.css",
    "results.html",
    "mathlive.min.js",
    "engine.zip",
    "version.json",
)


class WebBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name) / "dist"
        subprocess.run(
            [sys.executable, str(BUILD), "--no-pyodide", "--out", str(cls.out)],
            check=True,
            capture_output=True,
            text=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def names(self):
        with zipfile.ZipFile(self.out / "engine.zip") as archive:
            return archive.namelist()

    def test_dist_files_present(self):
        for name in SITE_FILES:
            self.assertTrue((self.out / name).is_file(), name)
        self.assertTrue((self.out / "fonts").is_dir())
        self.assertTrue(any((self.out / "fonts").iterdir()))
        for icon in ("icon-180.png", "icon-192.png", "icon-512.png", "icon.svg"):
            self.assertTrue((self.out / "icons" / icon).is_file(), icon)

    def test_engine_zip_contents(self):
        names = self.names()
        for required in (
            "calculation.py",
            "web_api.py",
            "solving/__init__.py",
            "math_editor/syntax.py",
            "math_editor/__init__.py",
        ):
            self.assertIn(required, names)
        for name in names:
            self.assertNotIn("/tests/", name)
            self.assertNotIn("__pycache__", name)
            self.assertFalse(Path(name).name.startswith("qt_"), name)
        self.assertNotIn("math_editor/panel.py", names)
        for excluded in ("run_tests.py", "symbolic_service.py", "Integral_Calculator.py"):
            self.assertNotIn(excluded, names)

    def test_theme_css_values(self):
        css = (self.out / "theme.css").read_text(encoding="utf-8")
        self.assertIn("--bg: #ece9d8", css)
        self.assertIn("--field-border: #7f9db9", css)
        self.assertIn("--entry-bg: #ffffff", css)
        self.assertIn("--accent-hover: #003c74", css)
        self.assertNotIn("--font: Courier New;", css)

    def test_version_json(self):
        data = json.loads((self.out / "version.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
        self.assertRegex(data["pyodide"], r"^\d+\.\d+\.\d+")
        self.assertNotIn("__VERSION__", (self.out / "sw.js").read_text(encoding="utf-8"))
        self.assertIn(data["version"], (self.out / "sw.js").read_text(encoding="utf-8"))

    def test_service_worker_shell_list(self):
        text = (self.out / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("__SHELL__", text)
        match = re.search(r"const SHELL = (\[.*?\]);", text, re.S)
        shell = json.loads(match.group(1))
        for name in ("./", "index.html", "engine.zip", "version.json", "mathlive.min.js"):
            self.assertIn(name, shell)
        self.assertTrue(any(name.startswith("fonts/") for name in shell))
        self.assertTrue(any(name.startswith("icons/") for name in shell))
        self.assertNotIn("sw.js", shell)
        self.assertFalse(any(name.startswith("pyodide/") for name in shell))

    def test_engine_zip_imports_without_qt(self):
        site = [
            str(p)
            for p in Path(sys.prefix).glob("lib/python*/site-packages")
            if (p / "numpy").is_dir()
        ]
        if not site:
            self.skipTest("no site-packages with numpy found")
        with tempfile.TemporaryDirectory() as unpacked:
            with zipfile.ZipFile(self.out / "engine.zip") as archive:
                archive.extractall(unpacked)
            code = (
                "import sys, json\n"
                f"sys.path[:0] = [{unpacked!r}]\n"
                f"sys.path.extend({site!r})\n"
                "import web_api\n"
                "out = web_api.start({'function': 'x^2', 'parameters': '', 'lower': '0',"
                " 'upper': '1', 'method': 'Auto'})\n"
                "assert 'PySide6' not in sys.modules\n"
                "print(json.dumps(out['path']))\n"
            )
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            result = subprocess.run(
                [sys.executable, "-I", "-c", code],
                capture_output=True,
                text=True,
                cwd=unpacked,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout.strip().splitlines()[-1]), "exact")


if __name__ == "__main__":
    unittest.main()
