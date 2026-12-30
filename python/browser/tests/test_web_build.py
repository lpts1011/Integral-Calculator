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

    def test_page_labels(self):
        page = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>Integral Studio Web</title>", page)
        self.assertNotRegex(page, r"\$[a-zA-Z_]+")

    def test_the_engine_is_compiled_for_the_python_in_the_browser(self):
        lock = json.loads((ROOT / "web" / "pyodide.lock.json").read_text(encoding="utf-8"))
        same = lock["python"].split(".")[:2] == [str(n) for n in sys.version_info[:2]]
        modules = [name for name in self.names() if name.endswith((".py", ".pyc"))]
        self.assertGreater(len(modules), 500)
        # Another Python cannot write its bytecode, and packs the sources instead.
        self.assertEqual({Path(name).suffix for name in modules}, {".pyc" if same else ".py"})
        strict = [sys.executable, str(BUILD), "--no-pyodide", "--compiled", "--out"]
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([*strict, folder + "/dist"], capture_output=True, text=True)
            self.assertEqual(done.returncode == 0, same, done.stderr)

    def test_the_packed_engine_calculates(self):
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(self.out / "engine.zip") as archive:
                archive.extractall(folder)
            code = (
                "import sys; sys.path.insert(0, sys.argv[1]); import web_api, solve_api, line_reader\n"
                "s = web_api.start({'function': 'x*e^x'})\n"
                "r = web_api.exact(s['context'], s['path'])\n"
                "assert web_api.__file__.startswith(sys.argv[1])\n"
                "print(len(r['steps']), r['model']['exact']['latex'])"
            )
            done = subprocess.run(
                [sys.executable, "-B", "-c", code, folder],
                capture_output=True,
                text=True,
                cwd=folder,
                env={**os.environ, "PYTHONPATH": ""},
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"^[3-9]\d* .*e\^\{x\}")

    def test_engine_zip_contents(self):
        names = [re.sub(r"\.pyc$", ".py", name) for name in self.names()]
        for required in (
            "calculation.py",
            "web_api.py",
            "real_roots.py",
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
        self.assertIn("--bg: #c0c0c0", css)
        self.assertIn("--field-border: #808080", css)
        self.assertIn("--entry-bg: #ffffff", css)
        self.assertIn("--accent-hover: #000040", css)
        self.assertNotIn("--font: Courier New;", css)

    def test_version_json(self):
        data = json.loads((self.out / "version.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
        self.assertRegex(data["pyodide"], r"^\d+\.\d+\.\d+")
        self.assertNotIn("__VERSION__", (self.out / "sw.js").read_text(encoding="utf-8"))
        sw = (self.out / "sw.js").read_text(encoding="utf-8")
        self.assertIn(data["version"], sw)
        # The Pyodide files have their own cache, named after the pin.
        self.assertNotIn("__PYODIDE_VERSION__", sw)
        self.assertIn(f'const PYODIDE_VERSION = "{data["pyodide"]}";', sw)
        self.assertIn("const PYODIDE_CACHE = `${PYODIDE_PREFIX}${PYODIDE_VERSION}`;", sw)
        # Only the shell bypasses the HTTP cache; Pyodide's files reuse it.
        self.assertEqual(sw.count('cache: "reload"'), 1)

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
        # Large, and fetched only when it is needed: a cache of its own.
        self.assertFalse(any(name.startswith("fricas/dist/") for name in shell))
        self.assertIn("fricas/index.mjs", shell)
        self.assertRegex(text, r'FRICAS_CACHE = "studioweb-fricas-[0-9a-f]{8}"')

    def shell_cache(self, out):
        text = (out / "sw.js").read_text(encoding="utf-8")
        version = re.search(r'const VERSION = "([^"]+)";', text).group(1)
        digest = re.search(r'const SHELL_HASH = "([^"]+)";', text).group(1)
        self.assertRegex(digest, r"^[0-9a-f]{8}$")
        self.assertIn("const CACHE = `studioweb-${VERSION}-${SHELL_HASH}`;", text)
        return f"studioweb-{version}-{digest}"

    def test_shell_cache_name_follows_the_content(self):
        import importlib.util
        import shutil

        spec = importlib.util.spec_from_file_location("web_build", BUILD)
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        version = build.read_version()
        name = self.shell_cache(self.out)
        self.assertTrue(name.startswith(f"studioweb-{version}-"))
        with tempfile.TemporaryDirectory() as tmp:
            again = Path(tmp) / "again"
            # In a process full of other modules, which must not matter.
            import web_api  # noqa: F401

            build.build(again, Path(tmp) / "cache", with_pyodide=False)
            self.assertEqual(
                (again / "engine.zip").read_bytes(), (self.out / "engine.zip").read_bytes()
            )
            self.assertEqual(self.shell_cache(again), name)

            changed = Path(tmp) / "changed"
            shutil.copytree(again, changed)
            shutil.copy2(ROOT / "web" / "sw.js", changed / "sw.js")
            with (changed / "app.js").open("a", encoding="utf-8") as handle:
                handle.write("\n// changed\n")
            build.write_service_worker(changed, version, "0.0.0")
            self.assertNotEqual(self.shell_cache(changed), name)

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
