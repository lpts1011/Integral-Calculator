import re
import unittest
from pathlib import Path

from app_version import app_version


class VersionTests(unittest.TestCase):
    def test_web_version(self):
        version = (Path(__file__).resolve().parents[2] / "VERSION").read_text().strip()
        self.assertIsNotNone(re.fullmatch(r"[0-9]+[.][0-9]+", version))
        self.assertEqual(app_version(), version)
