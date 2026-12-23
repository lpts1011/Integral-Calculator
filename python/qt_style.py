"""Shared Qt controls and application palette."""

from __future__ import annotations

from pathlib import Path

from app_version import app_version
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication
from theme_utils import CLASSIC, THEMES


def stylesheet(theme: dict[str, str]) -> str:
    clr = theme
    szRaised = f"{clr['bevel_light']} {clr['bevel_dark']} {clr['bevel_dark']} {clr['bevel_light']}"
    szInset = f"{clr['bevel_dark']} {clr['bevel_light']} {clr['bevel_light']} {clr['bevel_dark']}"
    szButton = (
        f"{clr['bevel_light']} {clr['border_strong']} {clr['border_strong']} {clr['bevel_light']}"
    )
    return f"""
QMainWindow, QDialog, QMenuBar, QStatusBar {{ background: {clr["bg"]}; color: {clr["fg"]}; }}
QLabel {{ background: transparent; }}
QGroupBox#grpIntegral {{
    border: 2px groove {clr["bg"]}; margin-top: 9px; padding-top: 6px;
    font-weight: bold;
}}
QGroupBox#grpIntegral::title {{
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 9px; padding: 0 5px; background: {clr["bg"]};
}}
QMenuBar::item {{ padding: 3px 9px; background: transparent; }}
QMenuBar::item:selected, QMenu::item:selected {{
    background: {clr["accent"]}; color: {clr["accent_fg"]};
}}
QMenu {{
    background: {clr["menu_bg"]}; color: {clr["fg"]};
    border: 2px solid; border-color: {szButton}; padding: 2px;
}}
QMenu::item {{ padding: 4px 24px 4px 22px; }}
QMenu::item:disabled {{ color: {clr["muted"]}; }}
QMenu::separator {{ height: 1px; background: {clr["bevel_dark"]}; margin: 3px 2px; }}

QToolBar {{ background: {clr["bg"]}; border: 0; spacing: 2px; }}
QToolBar#mainToolbar {{
    border-top: 1px solid {clr["bevel_light"]}; border-bottom: 1px solid {clr["bevel_dark"]};
    padding: 3px 4px;
}}
QPushButton, QToolBar QToolButton, QDialog#mathKeyboardWindow QToolButton {{
    background: {clr["button_bg"]}; color: {clr["button_fg"]};
    border: 2px solid; border-color: {szButton}; border-radius: 0; padding: 4px 12px;
}}
QToolBar QToolButton {{ border-color: {szRaised}; padding: 3px 6px; }}
QDialog#mathKeyboardWindow QToolButton {{ padding: 2px; }}
QPushButton:hover, QToolBar QToolButton:hover, QDialog#mathKeyboardWindow QToolButton:hover {{
    color: {clr["accent"]}; border-color: {szButton};
}}
QPushButton:checked, QPushButton:pressed, QToolBar QToolButton:checked,
QToolBar QToolButton:pressed, QDialog#mathKeyboardWindow QToolButton:pressed {{
    background: {clr["accent_soft"]}; border-color: {szInset};
}}
QPushButton:pressed {{ padding: 5px 11px 3px 13px; }}
QPushButton:disabled, QToolButton:disabled {{ color: {clr["muted"]}; border-color: {szRaised}; }}
QPushButton#primaryButton {{ font-weight: bold; color: {clr["accent"]}; }}
QPushButton:focus {{ outline: 1px dotted {clr["fg"]}; outline-offset: -4px; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit,
QListWidget, QTableWidget {{
    background: {clr["entry_bg"]}; color: {clr["entry_fg"]};
    border: 2px solid {clr["field_border"]}; border-color: {szInset}; border-radius: 0;
    padding: 2px 4px;
    selection-background-color: {clr["accent"]}; selection-color: {clr["accent_fg"]};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {clr["accent"]}; }}
QComboBox QAbstractItemView {{
    background: {clr["entry_bg"]}; color: {clr["fg"]};
    selection-background-color: {clr["accent"]}; selection-color: {clr["accent_fg"]};
}}
QListWidget::item {{ padding: 2px 4px; }}
QListWidget::item:selected {{ background: {clr["accent"]}; color: {clr["accent_fg"]}; }}
QHeaderView::section {{
    background: {clr["bg"]}; color: {clr["fg"]}; padding: 3px;
    border: 1px solid; border-color: {szRaised};
}}
QTabWidget::pane {{ border: 2px solid; border-color: {szRaised}; background: {clr["bg"]}; }}
QTabBar::tab {{
    padding: 4px 12px; background: {clr["bg"]}; color: {clr["fg"]};
    border: 2px solid; border-color: {szRaised}; border-bottom: 0;
}}
QTabBar::tab:selected {{ color: {clr["tab_highlight"]}; font-weight: bold; }}
QTabBar::tab:hover:!selected {{ background: {clr["surface_muted"]}; }}
QScrollArea#leftScroll, QWidget#leftWorkspace {{ background: {clr["bg"]}; }}
QLabel#parameterName {{ font-weight: bold; }}
QStatusBar::item {{ border: 0; }}
QStatusBar QLabel {{
    border: 1px solid; border-color: {szInset}; padding: 1px 6px;
}}
QSplitter::handle {{ background: {clr["bg"]}; }}
QProgressBar {{
    border: 2px solid; border-color: {szInset}; background: {clr["bg"]};
    text-align: center; color: {clr["fg"]};
}}
QProgressBar::chunk {{ background: {clr["progress"]}; width: 8px; margin: 1px; }}
QSlider::groove:horizontal {{
    height: 3px; background: {clr["entry_bg"]}; border: 1px solid; border-color: {szInset};
}}
QSlider::sub-page:horizontal {{ background: {clr["accent"]}; }}
QSlider::handle:horizontal {{
    width: 10px; margin: -7px 0;
    background: {clr["bg"]}; border: 2px solid; border-color: {szButton};
}}
"""


def apply_palette(app: QApplication, theme: dict[str, str]) -> None:
    palApp = app.palette()
    mapRoles = {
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
    for nRole, clrValue in mapRoles.items():
        palApp.setColor(nRole, QColor(clrValue))
    app.setPalette(palApp)


def configure_application(app: QApplication) -> None:
    app.setApplicationName("Integral Calculator")
    app.setOrganizationName("Peichi Li")
    app.setApplicationVersion(app_version())
    app.setStyle("Fusion")
    apply_palette(app, THEMES[CLASSIC])
    fntApp = app.font()
    fntApp.setFamily(THEMES[CLASSIC]["font"])
    fntApp.setStyleHint(QFont.StyleHint.TypeWriter)
    app.setFont(fntApp)
    # The packaged app has its icon already; this is for a run from the source.
    pathIcon = Path(__file__).resolve().parent / "assets" / "icon" / "IntegralCalculator.png"
    if pathIcon.is_file():
        app.setWindowIcon(QIcon(str(pathIcon)))
