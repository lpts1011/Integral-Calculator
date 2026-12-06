import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import license_files

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTICES = {
    "mathlive_mit_license.txt",
    "numpy_bsd_license.txt",
    "solving_authors.txt",
    "solving_bsd_license.txt",
}


def _git(root, *args):
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        check=True,
        capture_output=True,
    )


class LicenseFilesTests(unittest.TestCase):
    def test_both_apps_bundle_the_licenses(self):
        for spec in ("macos_app.spec", "windows_app.spec"):
            with self.subTest(spec=spec):
                source = (PROJECT_ROOT / spec).read_text(encoding="utf-8")
                self.assertIn("from license_files import license_datas", source)
                self.assertIn("*license_datas(", source)

    def test_uses_the_working_tree_when_the_files_are_there(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "LICENSES").mkdir()
            (root / "LICENSE").write_text("project", encoding="utf-8")
            datas = license_files.license_datas(root / "stage", repo_root=root)
        self.assertEqual(
            datas,
            [(str(root / "LICENSE"), "LICENSES"), (str(root / "LICENSES"), "LICENSES")],
        )

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_takes_hidden_files_from_the_last_commit(self):
        # A sparse checkout leaves the license files out of the working tree.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            (root / "LICENSES").mkdir(parents=True)
            (root / "LICENSE").write_text("project license", encoding="utf-8")
            for name in NOTICES:
                (root / "LICENSES" / name).write_text(name, encoding="utf-8")
            _git(root, "init", "-q")
            _git(root, "add", ".")
            _git(root, "commit", "-q", "-m", "licenses")
            shutil.rmtree(root / "LICENSES")
            (root / "LICENSE").unlink()

            stage = Path(temp) / "stage"
            datas = license_files.license_datas(stage, repo_root=root)

            self.assertEqual(
                datas,
                [(str(stage / "LICENSE"), "LICENSES"), (str(stage / "LICENSES"), "LICENSES")],
            )
            self.assertEqual((stage / "LICENSE").read_text(encoding="utf-8"), "project license")
            self.assertEqual({path.name for path in (stage / "LICENSES").iterdir()}, NOTICES)


if __name__ == "__main__":
    unittest.main()
