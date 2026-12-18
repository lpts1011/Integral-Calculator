"""The Windows build runs SymPy and the Rubi rules; Giac and FriCAS are not offered there."""

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import fricas_session
import giac_engine  # noqa: F401  Loads its dependencies before sys.platform is patched.

PROJECT = Path(__file__).resolve().parents[1]


def _fresh_giac_engine():
    """Import giac_engine again as a separate module, as a Windows Python would."""
    spec = importlib.util.spec_from_file_location(
        "giac_engine_on_windows", PROJECT / "giac_engine.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WindowsEnginesTests(unittest.TestCase):
    def test_giac_engine_imports_without_the_resource_module(self):
        # Windows Python has no resource module; None makes "import resource" fail.
        with patch.dict(sys.modules, {"resource": None}), patch.object(sys, "platform", "win32"):
            module = _fresh_giac_engine()
            self.assertFalse(module.giac_available())
            self.assertIsNone(module.run_giac("1"))

    def test_fricas_is_unavailable_on_windows(self):
        installed = (["FRICASsys"], {})
        with (
            patch.object(fricas_session, "_wheel_runtime", return_value=installed),
            patch.object(fricas_session.shutil, "which", return_value="C:/fricas/fricas.exe"),
        ):
            # Without the platform guard a runtime would be found. On a Windows
            # runner sys.platform is win32 already, so name another platform.
            with patch.object(sys, "platform", "darwin"):
                self.assertIsNotNone(fricas_session.fricas_command())
            with patch.object(sys, "platform", "win32"):
                self.assertIsNone(fricas_session.fricas_command())
        with patch.object(sys, "platform", "win32"):
            self.assertFalse(fricas_session.preload_modules(PROJECT / "build" / "unused"))


class WindowsBuildFilesTests(unittest.TestCase):
    def test_build_files_exist(self):
        for relative in (
            "python/windows_app.spec",
            "python/build_windows_app.bat",
            "python/requirements-windows.txt",
            ".github/workflows/windows.yml",
        ):
            with self.subTest(relative=relative):
                self.assertTrue((PROJECT.parent / relative).is_file())

    def test_windows_spec_bundles_neither_giac_nor_fricas_nor_macos_numpy(self):
        spec = (PROJECT / "windows_app.spec").read_text(encoding="utf-8")
        for word in ("giac", "fricas", '("numpy", "numpy")'):
            with self.subTest(word=word):
                self.assertNotIn(word, spec.lower() if word != '("numpy", "numpy")' else spec)
        # The hook keeps PyInstaller from collecting the vendored macOS NumPy.
        self.assertIn('hookspath=["hooks"]', spec)

    def test_windows_requirements_have_no_passagemath(self):
        requirements = (PROJECT / "requirements-windows.txt").read_text(encoding="utf-8")
        self.assertNotIn("passagemath", requirements)
        self.assertIn("PySide6==6.11.1", requirements)

    def test_workflow_names_the_package_by_the_version_file(self):
        workflow = (PROJECT.parent / ".github" / "workflows" / "windows.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("runs-on: windows-latest", workflow)
        self.assertIn("python run_tests.py", workflow)
        self.assertIn("Get-Content ../VERSION", workflow)
        self.assertNotIn("v8.4", workflow)


if __name__ == "__main__":
    unittest.main()
