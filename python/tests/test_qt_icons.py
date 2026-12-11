import unittest

from PySide6.QtWidgets import QApplication


class ToolbarIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_every_icon_draws_something(self):
        from qt_icons import ICON_NAMES, toolbar_icon

        self.assertEqual(ICON_NAMES, ("keyboard", "steps", "history", "tools", "examples", "help"))
        for name in ICON_NAMES:
            with self.subTest(icon=name):
                image = toolbar_icon(name, "#475569").pixmap(24, 24).toImage()
                drawn = any(
                    image.pixelColor(x, y).alpha() > 0
                    for x in range(image.width())
                    for y in range(image.height())
                )
                self.assertTrue(drawn)

    def test_unknown_icon_is_an_error(self):
        from qt_icons import toolbar_icon

        with self.assertRaises(KeyError):
            toolbar_icon("nope", "#000000")


if __name__ == "__main__":
    unittest.main()
