"""The application's look: Qt's Fusion style, a palette and one style sheet per theme.

The colours come from theme_utils.THEMES so the graph, the web pages and the
widgets share them. The look is the Windows XP "Classic" one: beige surfaces,
bevelled tool buttons, square fields and Courier New.
"""

from __future__ import annotations

from app_version import app_version
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication
from theme_utils import CLASSIC, THEMES


def stylesheet(theme: dict[str, str]) -> str:
    t = theme
    raised = f"{t['bevel_light']} {t['bevel_dark']} {t['bevel_dark']} {t['bevel_light']}"
    sunken = f"{t['bevel_dark']} {t['bevel_light']} {t['bevel_light']} {t['bevel_dark']}"
    button_gradient = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #e3e0d2)"
    return f"""
QMainWindow {{ background: {t["bg"]}; }}
QLabel {{ background: transparent; }}

QMenuBar {{ background: {t["bg"]}; color: {t["fg"]}; }}
QMenuBar::item {{ background: transparent; padding: 3px 8px; }}
QMenuBar::item:selected {{ background: {t["accent"]}; color: {t["accent_fg"]}; }}
QMenu {{
    background: {t["menu_bg"]}; color: {t["fg"]};
    border: 1px solid {t["border_strong"]}; padding: 2px;
}}
QMenu::item {{ padding: 4px 24px 4px 22px; }}
QMenu::item:selected {{ background: {t["accent"]}; color: {t["accent_fg"]}; }}
QMenu::item:disabled {{ color: {t["muted"]}; }}
QMenu::separator {{ height: 1px; background: {t["grid"]}; margin: 3px 2px; }}

QToolBar {{ background: {t["bg"]}; border: 0; spacing: 2px; }}
QToolBar#mainToolbar {{
    border-top: 1px solid {t["bevel_light"]}; border-bottom: 1px solid {t["border_strong"]};
    padding: 2px 4px;
}}
QToolBar QToolButton {{
    color: {t["fg"]}; border: 1px solid transparent; border-radius: 0; padding: 3px 6px;
}}
QToolBar QToolButton:hover {{
    border: 1px solid {t["bevel_dark"]}; border-color: {raised};
}}
QToolBar QToolButton:checked, QToolBar QToolButton:pressed {{
    background: {t["surface_muted"]}; border: 1px solid {t["bevel_dark"]};
    border-color: {sunken};
}}

QPushButton {{
    background: {button_gradient}; color: {t["button_fg"]};
    border: 1px solid {t["accent_hover"]}; border-radius: 3px; padding: 4px 12px;
}}
QPushButton:hover {{ border-color: {t["tab_highlight"]}; }}
QPushButton:checked, QPushButton:pressed {{ background: {t["accent_soft"]}; }}
QPushButton:disabled {{
    background: {t["button_bg"]}; color: {t["muted"]}; border-color: {t["border_strong"]};
}}
QPushButton#primaryButton {{ border: 2px solid {t["accent_hover"]}; font-weight: 600; }}
QPushButton#primaryButton:hover {{ border-color: {t["tab_highlight"]}; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {t["entry_bg"]}; color: {t["entry_fg"]};
    border: 1px solid {t["field_border"]}; border-radius: 0; padding: 2px 4px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {t["accent"]}; }}
QComboBox QAbstractItemView {{
    background: {t["entry_bg"]}; color: {t["fg"]};
    selection-background-color: {t["accent"]}; selection-color: {t["accent_fg"]};
}}
QListWidget {{
    background: {t["entry_bg"]}; color: {t["entry_fg"]};
    border: 2px solid {t["bevel_dark"]}; border-color: {sunken}; border-radius: 0;
}}
QListWidget::item {{ padding: 2px 4px; }}
QListWidget::item:selected {{ background: {t["accent"]}; color: {t["accent_fg"]}; }}

QTabWidget::pane {{ border: 1px solid #919b9c; background: #fcfcfe; }}
QTabBar::tab {{
    padding: 4px 12px; background: {t["bg"]}; color: {t["fg"]};
    border: 1px solid #919b9c; border-bottom: 0;
    border-top-left-radius: 3px; border-top-right-radius: 3px;
}}
QTabBar::tab:selected {{
    background: #fcfcfe; border-top: 3px solid {t["tab_highlight"]};
}}
QTabBar::tab:hover:!selected {{ background: {t["surface_muted"]}; }}

QStatusBar {{ background: {t["bg"]}; color: {t["fg"]}; }}
QStatusBar::item {{ border: 0; }}
QStatusBar QLabel {{
    border: 1px solid {t["bevel_dark"]}; border-color: {sunken}; padding: 0 6px;
}}

QSplitter::handle {{ background: {t["bg"]}; }}
QProgressBar {{
    border: 1px solid {t["bevel_dark"]}; border-color: {sunken}; border-radius: 0;
    background: {t["entry_bg"]}; text-align: center; color: {t["fg"]};
}}
QProgressBar::chunk {{ background: {t["progress"]}; width: 8px; margin: 1px; }}
QSlider::groove:horizontal {{
    height: 4px; background: {t["entry_bg"]}; border: 1px solid {t["bevel_dark"]};
}}
QSlider::sub-page:horizontal {{ background: {t["accent_soft"]}; }}
QSlider::handle:horizontal {{
    width: 10px; margin: -6px 0;
    background: {button_gradient}; border: 1px solid {t["accent_hover"]}; border-radius: 3px;
}}

QDialog#mathKeyboardWindow {{ background: {t["bg"]}; }}
QDialog#mathKeyboardWindow QToolButton {{
    background: {button_gradient}; color: {t["button_fg"]};
    border: 1px solid {t["accent_hover"]}; border-radius: 3px; padding: 3px;
}}
QDialog#mathKeyboardWindow QToolButton:hover {{ border-color: {t["tab_highlight"]}; }}
QDialog#mathKeyboardWindow QToolButton:pressed {{ background: {t["accent_soft"]}; }}
"""


def apply_palette(app: QApplication, theme: dict[str, str]) -> None:
    palette = app.palette()
    roles = {
        QPalette.ColorRole.Window: theme["bg"],
        QPalette.ColorRole.Base: theme["entry_bg"],
        QPalette.ColorRole.AlternateBase: theme["surface_muted"],
        QPalette.ColorRole.WindowText: theme["fg"],
        QPalette.ColorRole.Text: theme["entry_fg"],
        QPalette.ColorRole.Button: theme["button_bg"],
        QPalette.ColorRole.ButtonText: theme["button_fg"],
        QPalette.ColorRole.ToolTipBase: theme["panel"],
        QPalette.ColorRole.ToolTipText: theme["fg"],
        QPalette.ColorRole.PlaceholderText: theme["muted"],
        QPalette.ColorRole.Highlight: theme["accent"],
        QPalette.ColorRole.HighlightedText: theme["accent_fg"],
    }
    for role, colour in roles.items():
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)


def configure_application(app: QApplication) -> None:
    app.setApplicationName("Integral Calculator")
    app.setOrganizationName("Peichi Li")
    app.setApplicationVersion(app_version())
    app.setStyle("Fusion")
    apply_palette(app, THEMES[CLASSIC])
    font = app.font()
    font.setFamily(THEMES[CLASSIC]["font"])
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    app.setFont(font)
