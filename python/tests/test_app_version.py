import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent


class AppVersionTests(unittest.TestCase):
    def test_reads_the_repo_version(self):
        from app_version import app_version

        expected = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(app_version(), expected)
        self.assertTrue(expected)

    def test_frozen_app_reads_the_bundled_copy(self):
        import tempfile
        from unittest.mock import patch

        import app_version as module

        with tempfile.TemporaryDirectory() as bundle:
            (Path(bundle) / "VERSION").write_text("9.9\n", encoding="utf-8")
            with (
                patch.object(module.sys, "frozen", True, create=True),
                patch.object(module.sys, "_MEIPASS", bundle, create=True),
            ):
                self.assertEqual(module.app_version(), "9.9")

    def test_missing_file_gives_an_empty_version(self):
        import tempfile
        from unittest.mock import patch

        import app_version as module

        with tempfile.TemporaryDirectory() as empty:
            with (
                patch.object(module.sys, "frozen", True, create=True),
                patch.object(module.sys, "_MEIPASS", empty, create=True),
            ):
                self.assertEqual(module.app_version(), "")

    def test_version_is_bundled_in_both_specs(self):
        for spec in ("macos_app.spec", "windows_app.spec"):
            with self.subTest(spec=spec):
                source = (PROJECT_ROOT / spec).read_text(encoding="utf-8")
                self.assertIn('(os.path.join(SPECPATH, "..", "VERSION"), ".")', source)


if __name__ == "__main__":
    unittest.main()
