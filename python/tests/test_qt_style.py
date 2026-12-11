import unittest

from PySide6.QtWidgets import QApplication
from theme_utils import THEMES

NEW_KEYS = {"border_strong", "accent_hover", "surface_muted", "accent_soft"}


class ThemeColourTests(unittest.TestCase):
    def test_only_one_theme(self):
        self.assertEqual(list(THEMES), ["Light"])
        self.assertLessEqual(NEW_KEYS, set(THEMES["Light"]))

    def test_light_theme_uses_the_circuitcanvas_colours(self):
        light = THEMES["Light"]
        self.assertEqual(light["accent"], "#2563eb")
        self.assertEqual(light["bg"], "#f1f5f9")
        self.assertEqual(light["fg"], "#0f172a")


class StyleSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_stylesheet_styles_the_primary_button_and_menus(self):
        from qt_style import stylesheet

        for name, theme in THEMES.items():
            with self.subTest(theme=name):
                sheet = stylesheet(theme)
                for selector in ("#primaryButton", "QMenuBar", "QMenu", "QToolBar#mainToolbar"):
                    self.assertIn(selector, sheet)
                self.assertIn(theme["accent"], sheet)

    def test_configure_application_uses_fusion(self):
        from qt_style import configure_application

        configure_application(self.app)
        self.assertEqual(self.app.style().name().lower(), "fusion")
        self.assertEqual(self.app.applicationName(), "Integral Calculator")
        from app_version import app_version

        self.assertEqual(self.app.applicationVersion(), app_version())

    def test_palette_follows_the_theme(self):
        from PySide6.QtGui import QPalette
        from qt_style import apply_palette

        for name, theme in THEMES.items():
            with self.subTest(theme=name):
                apply_palette(self.app, theme)
                window = self.app.palette().color(QPalette.ColorRole.Window).name()
                self.assertEqual(window, theme["bg"])


class WebPageColourTests(unittest.TestCase):
    """The editor and results pages use the same colours as the widgets."""

    def test_pages_use_the_theme_colours(self):
        from pathlib import Path

        resources = Path(__file__).resolve().parents[1] / "math_editor" / "resources"
        light = THEMES["Light"]
        expected = {
            "results.html": (light["fg"], light["grid"], light["accent"]),
            "tool_results.html": (light["fg"], light["grid"], light["accent"]),
            "editor.html": (light["fg"], light["border_strong"], light["accent"]),
        }
        for page, colours in expected.items():
            source = (resources / page).read_text(encoding="utf-8")
            for colour in colours:
                with self.subTest(page=page, colour=colour):
                    self.assertIn(colour, source)

    def test_pages_have_no_dark_rules(self):
        from pathlib import Path

        resources = Path(__file__).resolve().parents[1] / "math_editor" / "resources"
        for page in ("editor.html", "results.html", "tool_results.html"):
            with self.subTest(page=page):
                source = (resources / page).read_text(encoding="utf-8")
                self.assertNotIn('data-theme="Dark"', source)

    def test_editor_page_sits_on_the_panel_colour(self):
        # A transparent page would show the web view's own canvas.
        from pathlib import Path

        source = (
            Path(__file__).resolve().parents[1] / "math_editor" / "resources" / "editor.html"
        ).read_text(encoding="utf-8")
        light = THEMES["Light"]
        self.assertIn(f"--page-bg: {light['panel']};", source)
        self.assertIn("html, body { margin: 0; padding: 0; background: var(--page-bg); }", source)


if __name__ == "__main__":
    unittest.main()
