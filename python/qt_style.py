"""The application's look: Qt's Fusion style, a palette and one style sheet per theme.

The colours come from theme_utils.THEMES so the graph, the web pages and the
widgets share them. The shapes follow CircuitCanvas: white panels with thin
borders, rounded inputs and buttons, and one blue main button.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from app_version import app_version
from theme_utils import THEMES


def stylesheet(theme: dict[str, str]) -> str:
    t = theme
    return f"""
QMainWindow {{ background: {t["bg"]}; }}
QLabel {{ background: transparent; }}

QMenuBar {{ background: {t["panel"]}; color: {t["fg"]}; border-bottom: 1px solid {t["grid"]}; }}
QMenuBar::item {{ background: transparent; padding: 4px 10px; }}
QMenuBar::item:selected {{ background: {t["bg"]}; border-radius: 4px; }}
QMenu {{
    background: {t["panel"]}; color: {t["fg"]};
    border: 1px solid {t["border_strong"]}; border-radius: 6px; padding: 4px;
}}
QMenu::item {{ padding: 5px 24px 5px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t["accent"]}; color: {t["accent_fg"]}; }}
QMenu::item:disabled {{ color: {t["muted"]}; }}
QMenu::separator {{ height: 1px; background: {t["grid"]}; margin: 4px 6px; }}

QToolBar {{ background: {t["panel"]}; border: 0; spacing: 4px; }}
QToolBar#mainToolbar {{
    border-bottom: 1px solid {t["grid"]}; padding: 4px 8px;
}}
QToolBar QToolButton {{
    color: {t["fg"]}; border: 1px solid transparent; border-radius: 6px; padding: 4px 8px;
}}
QToolBar QToolButton:hover {{ background: {t["bg"]}; }}
QToolBar QToolButton:checked {{
    background: {t["accent_soft"]}; color: {t["accent"]}; border-color: {t["accent"]};
}}

QPushButton {{
    background: {t["button_bg"]}; color: {t["button_fg"]};
    border: 1px solid {t["border_strong"]}; border-radius: 6px; padding: 6px 12px;
}}
QPushButton:hover {{ background: {t["surface_muted"]}; border-color: {t["muted"]}; }}
QPushButton:checked {{
    background: {t["accent_soft"]}; border-color: {t["accent"]}; color: {t["accent"]};
}}
QPushButton:disabled {{ color: {t["muted"]}; border-color: {t["grid"]}; }}
QPushButton#primaryButton {{
    background: {t["accent"]}; color: {t["accent_fg"]}; border-color: {t["accent"]};
    font-weight: 600;
}}
QPushButton#primaryButton:hover {{
    background: {t["accent_hover"]}; border-color: {t["accent_hover"]};
}}
QPushButton#primaryButton:disabled {{
    background: {t["border_strong"]}; border-color: {t["border_strong"]};
}}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {t["entry_bg"]}; color: {t["entry_fg"]};
    border: 1px solid {t["border_strong"]}; border-radius: 6px; padding: 4px 6px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {t["accent"]}; }}
QComboBox QAbstractItemView {{
    background: {t["panel"]}; color: {t["fg"]};
    selection-background-color: {t["accent"]}; selection-color: {t["accent_fg"]};
}}
QListWidget {{
    background: {t["entry_bg"]}; color: {t["entry_fg"]};
    border: 1px solid {t["grid"]}; border-radius: 6px; padding: 2px;
}}
QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {t["accent"]}; color: {t["accent_fg"]}; }}

QTabWidget::pane {{ border: 0; border-top: 1px solid {t["grid"]}; background: {t["panel"]}; }}
QTabBar::tab {{
    padding: 8px 14px; background: transparent; color: {t["muted"]};
    border: 0; border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {t["fg"]}; border-bottom: 2px solid {t["accent"]}; }}
QTabBar::tab:hover {{ color: {t["fg"]}; }}

QSplitter::handle {{ background: {t["bg"]}; }}
QProgressBar {{
    border: 1px solid {t["grid"]}; border-radius: 6px; background: {t["panel"]};
    text-align: center; color: {t["fg"]};
}}
QProgressBar::chunk {{ background: {t["accent"]}; border-radius: 5px; }}
QSlider::groove:horizontal {{ height: 4px; background: {t["border_strong"]}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t["accent"]}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; margin: -6px 0; border-radius: 7px;
    background: {t["panel"]}; border: 1px solid {t["border_strong"]};
}}

QDialog#mathKeyboardWindow {{ background: {t["panel"]}; }}
QDialog#mathKeyboardWindow QToolButton {{
    background: {t["entry_bg"]}; color: {t["entry_fg"]};
    border: 1px solid {t["grid"]}; border-radius: 6px; padding: 4px;
}}
QDialog#mathKeyboardWindow QToolButton:hover {{
    border-color: {t["accent"]}; background: {t["accent_soft"]};
}}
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
    apply_palette(app, THEMES["Light"])
