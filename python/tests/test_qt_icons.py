import unittest

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication


class ToolbarIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_every_icon_draws_in_its_colour(self):
        from qt_icons import ICON_COLOURS, ICON_NAMES, toolbar_icon

        self.assertEqual(
            ICON_NAMES, ("keyboard", "steps", "history", "tools", "examples", "help", "mode")
        )
        for name in ICON_NAMES:
            with self.subTest(icon=name):
                image = toolbar_icon(name).pixmap(48, 48).toImage()
                opaque = {
                    image.pixelColor(x, y).rgb()
                    for x in range(image.width())
                    for y in range(image.height())
                    if image.pixelColor(x, y).alpha() == 255
                }
                self.assertIn(QColor(ICON_COLOURS[name]).rgb(), opaque)
                self.assertGreaterEqual(len(opaque), 2)

    def test_unknown_icon_raises(self):
        from qt_icons import toolbar_icon

        with self.assertRaises(KeyError):
            toolbar_icon("nope")

    def test_icons_have_their_own_colours(self):
        from qt_icons import ICON_COLOURS

        self.assertGreaterEqual(len(set(ICON_COLOURS.values())), 5)


if __name__ == "__main__":
    unittest.main()
