import unittest

from PySide6.QtWidgets import QApplication
from theme_utils import CLASSIC, THEMES

FONT_STACK = '"Courier New", Courier, monospace'


class ThemeColourTests(unittest.TestCase):
    def test_only_one_theme(self):
        self.assertEqual(list(THEMES), [CLASSIC])

    def test_classic_colours(self):
        classic = THEMES[CLASSIC]
        self.assertEqual(classic["bg"], "#c0c0c0")
        self.assertEqual(classic["accent"], "#000080")
        self.assertEqual(classic["fg"], "#000000")
        self.assertEqual(classic["font"], "Courier New")
        self.assertEqual(classic["field_border"], "#808080")


class StyleSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_stylesheet_is_classic(self):
        from qt_style import stylesheet

        theme = THEMES[CLASSIC]
        sheet = stylesheet(theme)
        selectors = (
            "#primaryButton",
            "QMenuBar",
            "QMenu",
            "QToolBar#mainToolbar",
            "QStatusBar",
            "QTabBar::tab:selected",
        )
        for selector in selectors:
            self.assertIn(selector, sheet)
        for key in ("tab_highlight", "field_border", "bevel_dark"):
            self.assertIn(theme[key], sheet)
        self.assertNotIn("border-radius: 6px", sheet)

    def test_configure_application_uses_fusion_and_courier_new(self):
        from qt_style import configure_application

        configure_application(self.app)
        self.assertEqual(self.app.style().name().lower(), "fusion")
        self.assertEqual(self.app.applicationName(), "Integral Calculator")
        self.assertFalse(self.app.windowIcon().isNull())
        self.assertEqual(self.app.font().family(), "Courier New")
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
        classic = THEMES[CLASSIC]
        colours = (classic["fg"], classic["field_border"], classic["accent"])
        for page in ("results.html", "editor.html"):
            source = (resources / page).read_text(encoding="utf-8")
            for colour in colours:
                with self.subTest(page=page, colour=colour):
                    self.assertIn(colour, source)
            with self.subTest(page=page, check="font"):
                self.assertIn(FONT_STACK, source)

    def test_pages_have_no_dark_rules(self):
        from pathlib import Path

        resources = Path(__file__).resolve().parents[1] / "math_editor" / "resources"
        for page in ("editor.html", "results.html"):
            with self.subTest(page=page):
                source = (resources / page).read_text(encoding="utf-8")
                self.assertNotIn('data-theme="Dark"', source)

    def test_editor_page_sits_on_the_panel_colour(self):
        # A transparent page would show the web view's own canvas.
        from pathlib import Path

        source = (
            Path(__file__).resolve().parents[1] / "math_editor" / "resources" / "editor.html"
        ).read_text(encoding="utf-8")
        classic = THEMES[CLASSIC]
        self.assertIn(f"--page-bg: {classic['panel']};", source)
        self.assertIn("html, body { margin: 0; padding: 0; background: var(--page-bg); }", source)


if __name__ == "__main__":
    unittest.main()
