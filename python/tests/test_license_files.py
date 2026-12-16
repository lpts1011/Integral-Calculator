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


def _repo_text(relative):
    """A file's text from the working tree, or from the last commit when sparse checkout hides it."""
    path = PROJECT_ROOT.parent / relative
    if path.exists():
        return path.read_text(encoding="utf-8")
    done = subprocess.run(
        ["git", "-C", str(PROJECT_ROOT.parent), "show", f"HEAD:{relative}"],
        capture_output=True,
        text=True,
    )
    return done.stdout if done.returncode == 0 else None


class ProjectLicenseTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_project_license_is_gpl_v3(self):
        text = _repo_text("LICENSE")
        self.assertTrue(text.lstrip().startswith("GNU GENERAL PUBLIC LICENSE"))
        self.assertIn("Version 3, 29 June 2007", text)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_giac_notice_is_bundled(self):
        text = _repo_text("LICENSES/giac_gpl_notice.txt")
        self.assertIsNotNone(text)
        self.assertIn("Giac", text)
        self.assertIn("GPL", text)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_fricas_and_ecl_notices(self):
        fricas = _repo_text("LICENSES/fricas_bsd_license.txt")
        self.assertIsNotNone(fricas)
        self.assertIn("FriCAS", fricas)
        self.assertIn("BSD-3-Clause", fricas)
        ecl = _repo_text("LICENSES/ecl_lgpl_notice.txt")
        self.assertIsNotNone(ecl)
        self.assertIn("LGPL-2.1-or-later", ecl)
        for library in ("libecl", "libgmp", "libgc", "libffi"):
            with self.subTest(library=library):
                self.assertIn(library, ecl)
        self.assertIn("FriCAS", _repo_text("README.md"))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_giac_notice_names_every_bundled_library(self):
        import importlib.util

        spec = importlib.util.find_spec("passagemath_giac")
        if spec is None:
            self.skipTest("passagemath-giac is not installed")
        folder = Path(next(iter(spec.submodule_search_locations))) / ".dylibs"
        names = {
            "libgiac": "Giac",
            "libpari": "PARI",
            "libgsl": "GSL",
            "libgslcblas": "GSL",
            "libglpk": "GLPK",
            "libreadline": "readline",
            "libgmp": "GMP",
            "libmpfr": "MPFR",
            "libmpfi": "MPFI",
            "libecm": "GMP-ECM",
            "libintl": "gettext",
            "libgfortran": "libgfortran",
            "libquadmath": "libquadmath",
            "libcurl": "curl",
            "libssl": "OpenSSL",
            "libcrypto": "OpenSSL",
            "libopenblasp": "OpenBLAS",
            "libprimesieve": "primesieve",
            "libcliquer": "cliquer",
            "libz": "zlib",
        }
        notice = _repo_text("LICENSES/giac_gpl_notice.txt")
        for library in sorted(folder.glob("*.dylib")):
            stem = library.name.split(".")[0].split("-")[0]
            with self.subTest(library=library.name):
                self.assertIn(stem, names, "a new library needs its notice")
                self.assertIn(names[stem], notice)

    def test_readme_names_gpl_and_only_mac_and_web(self):
        readme = (PROJECT_ROOT.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("GPL", readme)
        self.assertNotIn("license-MIT", readme)
        self.assertNotIn("Windows", readme)

    def test_windows_builds_are_removed(self):
        for relative in (
            "python/windows_app.spec",
            "python/build_windows_app.bat",
            "python/requirements-windows.txt",
            ".github/workflows/windows.yml",
        ):
            with self.subTest(relative=relative):
                self.assertFalse((PROJECT_ROOT.parent / relative).exists())


class LicenseFilesTests(unittest.TestCase):
    def test_the_app_bundles_the_licenses(self):
        for spec in ("macos_app.spec",):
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
