"""The list of files that the page keeps for use without the server."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402


class OfflineFilesTests(unittest.TestCase):
    def test_what_the_page_loads_is_there_and_nothing_else(self):
        files = serve.offline_files()
        for name in ("index.html", "style.css", "js/main.js", "js/solver-worker.js"):
            self.assertIn(name, files)
        self.assertIn("pyodide/pyodide.asm.wasm", files)
        wheels = " ".join(name for name in files if name.endswith(".whl"))
        for name in ("numpy", "scipy", "mpmath"):
            self.assertIn(name, wheels)
        self.assertNotIn("matplotlib", wheels)
        self.assertNotIn("sw.js", files)


if __name__ == "__main__":
    unittest.main()
