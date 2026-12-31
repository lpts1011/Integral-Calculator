"""The window with the two modes."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

from app_version import app_version
from canvas_server import CanvasServer
from canvas_storage import CHOSEN, COPY, CanvasStorage
from PySide6.QtCore import (
    QCoreApplication,
    QDeadlineTimer,
    QEventLoop,
    QSettings,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QAction, QCloseEvent, QGuiApplication, QKeySequence
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from qt_style import stylesheet
from studio_calculator import StudioCalculator
from studio_updates import Updates
from theme_utils import CLASSIC, THEMES

NAME = "Integral Studio"
VERSION = app_version()
INTEGRAL, CANVAS = 0, 1
KEEP_EVERY_MS = 2000
MODES = ("Calculator", "Canvas")
# The silver gray of Integral Calculator.
DESKTOP_GRAY = "#c0c0c0"
HIGHLIGHT = "#ffffff"
SHADOW = "#808080"
TITLE_BLUE = "#000066"
PRESSED_GRAY = "#a8a8a8"

CANVAS_STYLE = f"""
html body.in-app {{
    --bg: {DESKTOP_GRAY};
    --soft: {PRESSED_GRAY};
    --navy: {TITLE_BLUE};
    --raised: inset 1px 1px {HIGHLIGHT}, inset -1px -1px #000,
              inset 2px 2px #dfdfdf, inset -2px -2px {SHADOW};
    --sunken: inset 1px 1px #000, inset -1px -1px {HIGHLIGHT},
              inset 2px 2px {SHADOW}, inset -2px -2px #dfdfdf;
}}
.in-app .toolbar {{ background: var(--bg); }}
.in-app .titlebar {{
    border: 1px solid;
    border-color: {HIGHLIGHT} #000 #000 {HIGHLIGHT};
}}
"""

# The input and the results of Integral are web pages with colours of their own.
CALCULATOR_STYLE = f"""
:root {{
    --page-bg: {DESKTOP_GRAY};
    --editor-focus: {TITLE_BLUE};
    --editor-border: {SHADOW};
    --accent: {TITLE_BLUE};
    --field-border: {SHADOW};
    --soft: {PRESSED_GRAY};
}}
body[data-part="summary"], html:has(body[data-part="summary"]) {{ background: {DESKTOP_GRAY}; }}
.label, .step-number, .method-picker button {{
    background: {DESKTOP_GRAY};
    border-color: {HIGHLIGHT} {SHADOW} {SHADOW} {HIGHLIGHT};
}}
.method-picker button.chosen {{
    background: {PRESSED_GRAY};
    border-color: {SHADOW} {HIGHLIGHT} {HIGHLIGHT} {SHADOW};
}}
"""

# What the menus offer in Canvas: (menu, text, shortcut, the button of its page).
CANVAS_ACTIONS = (
    ("file", "New Sheet", "Ctrl+N", "add-sheet"),
    ("file", "Rename Sheet…", "", "rename-sheet"),
    ("file", "Delete Sheet…", "", "delete-sheet"),
    ("file", "Clear Current Sheet…", "", "new"),
    ("file", "Save Graph…", "Ctrl+S", "save-graph"),
    ("view", "Toggle Graph Only", "Ctrl+Shift+G", "focus-graph"),
    ("view", "Show or Hide Steps", "", "fold-steps"),
    ("view", "History", "Ctrl+Shift+H", "open-history"),
    ("view", "Math Keyboard", "Ctrl+K", "open-keyboard"),
    ("help", "Examples", "", "open-examples"),
    ("help", "Canvas Help", "F1", "open-help"),
)
# The selected integral of the sheet and how it is solved, or null.
CHOSEN_INTEGRAL = (
    "(window.chosenIntegral?.() ? {...window.chosenIntegral(), ...window.chosenWay()} : null)"
)
OPEN_IN = ("Open in Canvas", "Open in Calculator")

ABOUT = f"""{NAME}
Version {VERSION}

Calculator: one integral at a time, with exact answers, steps and a graph.
Canvas: sheets with functions, equations, sliders and integrals.

Both modes use the same engines: SymPy, the Rubi rules, FriCAS and Giac.
Everything stays on this computer. Only Help > Check for Updates
uses the internet, to ask GitHub for the latest version.

GNU General Public License v3."""


def _appearance(style: str) -> QWebEngineScript:
    """Gives every page it is inserted for this style, after its own."""
    script = QWebEngineScript()
    script.setName("studio-appearance")
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
    script.setSourceCode(
        "{ const style = document.createElement('style');"
        f"style.textContent = {json.dumps(style)};"
        "document.head.appendChild(style); }"
    )
    return script


class CanvasPage(QWebEnginePage):
    """Only Canvas itself is shown; there are no links to other pages."""

    # Whether an integral is selected on the sheet.
    chosen = Signal(bool)
    saved = Signal(bool)

    def __init__(
        self, profile: QWebEngineProfile, address: str, storage: CanvasStorage, parent: QWidget
    ):
        super().__init__(profile, parent)
        self.address = address
        self.storage = storage
        script = QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setName("studio-storage")
        script.setSourceCode(storage.script())
        self.scripts().insert(script)
        self.scripts().insert(_appearance(CANVAS_STYLE))

    def javaScriptConsoleMessage(self, level, message: str, line: int, source: str) -> None:
        if message.startswith(CHOSEN):
            self.chosen.emit(message == f"{CHOSEN}true")
        elif message.startswith(COPY):
            QGuiApplication.clipboard().setText(message[len(COPY) :])
        elif self.storage.note(message):
            self.saved.emit(not self.storage.failed)
        else:
            super().javaScriptConsoleMessage(level, message, line, source)

    def acceptNavigationRequest(self, url: QUrl, _kind, main_frame: bool) -> bool:
        return not main_frame or url.toString().startswith(self.address)


class StudioWindow(QMainWindow):
    def __init__(
        self,
        settings: QSettings | None = None,
        server: CanvasServer | None = None,
        sheet: Path | None = None,
    ):
        """`sheet` is the file for what Canvas saves, and Integral's history is kept beside
        it; without it nothing is kept."""
        super().__init__()
        self.storage = CanvasStorage(sheet)
        self.settings = settings
        self.server = server or CanvasServer()
        self.setWindowTitle(NAME)

        # All Calculator components in this process use the Studio palette.
        THEMES[CLASSIC].update(
            bg=DESKTOP_GRAY,
            panel=DESKTOP_GRAY,
            button_bg=DESKTOP_GRAY,
            menu_bg=DESKTOP_GRAY,
            accent=TITLE_BLUE,
            accent_soft=PRESSED_GRAY,
            bevel_light=HIGHLIGHT,
            bevel_dark=SHADOW,
            field_border=SHADOW,
            tab_highlight=TITLE_BLUE,
            progress=TITLE_BLUE,
        )
        # Its web views use the default profile, Canvas has one of its own.
        looks = QWebEngineProfile.defaultProfile().scripts()
        if not looks.find("studio-appearance"):
            looks.insert(_appearance(CALCULATOR_STYLE))
        history = sheet.with_name("integral-history.json") if sheet else None
        self.calculator = StudioCalculator(settings=settings, history_path=history)
        self.calculator.setWindowFlags(Qt.WindowType.Widget)
        self.canvas = self._build_canvas()
        self.canvas_loaded = False
        self.closing = False
        self.ready = False
        self.pending = []
        self.loading = QTimer(self)
        self.loading.setSingleShot(True)
        self.loading.timeout.connect(self._check_canvas)
        self.canvas.page().saved.connect(self._saved)
        self.canvas.loadFinished.connect(self._loaded)
        self.canvas_chosen = False
        self.stack = QStackedWidget()
        self.stack.addWidget(self.calculator)
        self.stack.addWidget(self.canvas)

        client = QWidget()
        column = QVBoxLayout(client)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self._build_mode_bar())
        column.addWidget(self.stack, 1)
        self.setCentralWidget(client)
        self.calculator.storage_changed.connect(self._notice)
        self.calculator.draft_changed.connect(self._show_restore)
        self._build_menus()
        self._restore()
        # So that a crash or a power cut costs at most the last seconds of typing.
        self.kept_drafts = None
        self.keeper = QTimer(self)
        self.keeper.setInterval(KEEP_EVERY_MS)
        self.keeper.timeout.connect(self._keep_drafts)
        if settings is not None:
            self.keeper.start()

    # ---- building ----

    def _build_mode_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("modeBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        theme = THEMES[CLASSIC]
        style = f"""
QWidget#modeBar {{
    background: {DESKTOP_GRAY};
    border: 2px solid;
    border-color: {HIGHLIGHT} #000 #000 {HIGHLIGHT};
}}
QLabel {{
    background: {TITLE_BLUE}; color: white; font-weight: bold;
    border: 1px solid;
    border-color: {SHADOW} {HIGHLIGHT} {HIGHLIGHT} {SHADOW};
    padding: 2px 8px;
}}
QPushButton {{ min-width: 100px; padding: 3px 10px; }}
QPushButton:checked {{
    color: {TITLE_BLUE}; font-weight: bold;
    border-color: #000 {HIGHLIGHT} {HIGHLIGHT} #000;
}}
"""
        bar.setStyleSheet(stylesheet(theme) + style)
        row = QHBoxLayout(bar)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(3)
        self.mode_buttons = QButtonGroup(self)
        self.mode_buttons.setExclusive(True)
        for index, name in enumerate(MODES):
            button = QPushButton(name)
            button.setCheckable(True)
            # A click must leave the caret where it is.
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.mode_buttons.addButton(button, index)
            row.addWidget(button)
        self.notice = QLabel()
        self.notice.setStyleSheet("background: transparent; color: #000066; border: none;")
        row.addWidget(self.notice)
        row.addStretch(1)
        self.retry = QPushButton("Retry")
        self.retry.clicked.connect(self._start_canvas)
        self.retry.hide()
        row.addWidget(self.retry)
        self.restore_button = QPushButton("Restore draft")
        self.restore_button.clicked.connect(self._restore_draft)
        self.restore_button.setToolTip("Bring back the input that was replaced or reset")
        row.addWidget(self.restore_button)
        self.copy_button = QPushButton("Copy result")
        self.copy_menu = QMenu(self.copy_button)
        self.copy_menu.aboutToShow.connect(self._copy_options)
        self.copy_button.setMenu(self.copy_menu)
        row.addWidget(self.copy_button)
        self.open_button = QPushButton()
        self.open_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_button.clicked.connect(self.open_in_other_mode)
        row.addWidget(self.open_button)
        row.addSpacing(8)
        row.addWidget(QLabel(NAME))
        self.mode_buttons.idClicked.connect(self.set_mode)
        return bar

    def _build_canvas(self) -> QWebEngineView:
        view = QWebEngineView()
        # The web engine itself keeps nothing; canvas_storage.py does.
        self.profile = QWebEngineProfile(self)
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        self.profile.downloadRequested.connect(self._save_download)
        # Below the view, so that it is gone before its profile.
        page = CanvasPage(self.profile, self.server.address, self.storage, view)
        page.chosen.connect(self._canvas_chosen)
        view.setPage(page)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        return view

    def _load_canvas(self) -> None:
        """Only once Canvas is wanted: its engines take time and memory."""
        if not self.canvas_loaded:
            self.canvas_loaded = True
            self._start_canvas()

    def _start_canvas(self):
        if getattr(self, "failed", False):
            scripts = self.canvas.page().scripts()
            for script in scripts.find("studio-storage"):
                scripts.remove(script)
                script.setSourceCode(self.storage.script())
                scripts.insert(script)
        self.failed = False
        self.load_text = "Loading Canvas…"
        self.retry.hide()
        self.deadline = QDeadlineTimer(60000)
        self._notice()
        self.canvas.load(QUrl(self.server.address))
        self.loading.start(150)

    def _loaded(self, ok):
        if not ok:
            self._load_failed()

    def _saved(self, ok):
        self._notice()

    def _notice(self):
        if self.mode == CANVAS:
            message = (
                "Sheet not saved. Check disk space."
                if self.storage.failed
                else getattr(self, "load_text", "")
            )
        else:
            message = self.calculator.save_error
        self.notice.setText(message)
        self.notice.setVisible(bool(message))
        self.retry.setVisible(self.mode == CANVAS and getattr(self, "failed", False))

    def _load_failed(self):
        self.loading.stop()
        self.failed = True
        self.load_text = "Canvas could not start."
        self._notice()

    def _check_canvas(self):
        self.canvas.page().runJavaScript(
            "window.sheetIsRead && document.body?.dataset.engine === 'ready' "
            "? 'done' : document.body?.dataset.engine",
            self._canvas_state,
        )

    def _canvas_state(self, state):
        if self.closing:
            return
        if state == "done":
            self.ready = True
            self.load_text = ""
            for code in self.pending:
                self.canvas.page().runJavaScript(code)
            self.pending.clear()
        elif state == "failed" or self.deadline.hasExpired():
            self._load_failed()
            return
        else:
            if state:
                self.load_text = "Preparing math engine…" if state != "ready" else "Reading sheet…"
            self.loading.start(150)
        self._notice()

    def keyPressEvent(self, event):
        if (
            event.key() == Qt.Key.Key_Escape
            and self.mode == INTEGRAL
            and self.calculator.graph_action.isChecked()
        ):
            self.calculator.graph_action.setChecked(False)
            return
        super().keyPressEvent(event)

    def _restore_draft(self):
        self.calculator.restore_draft()

    def _show_restore(self):
        self.restore_button.setVisible(self.mode == INTEGRAL and self.calculator.draft is not None)

    def _copy_options(self):
        self.copy_menu.clear()
        values = self.calculator.copies()
        if not values:
            self.copy_menu.addAction("Calculate an integral first").setEnabled(False)
        for label, value in values.items():
            action = self.copy_menu.addAction(label)
            action.triggered.connect(lambda checked=False, text=value: self._copy(text))
        if self.calculator.has_steps():
            action = self.copy_menu.addAction("All steps")
            action.setToolTip("The explanations, and the formulas in LaTeX")
            action.triggered.connect(lambda: self.calculator.copy_steps(self._copy))

    def _copy(self, text):
        QGuiApplication.clipboard().setText(text)
        self.calculator.status_label.setText("Copied to clipboard.")

    def _build_menus(self) -> None:
        calculator = self.calculator
        # Move the complete menu bar. Two native bars compete for the Mac menu.
        menus = calculator.menuBar()
        menus.setParent(self)
        self.setMenuBar(menus)
        # The buttons at the top show the modes; these are their shortcuts.
        self.mode_actions = []
        for index, name in enumerate(MODES):
            action = QAction(name, self)
            action.setCheckable(True)
            action.setShortcut(QKeySequence(f"Ctrl+{index + 1}"))
            action.triggered.connect(lambda _checked=False, mode=index: self.set_mode(mode))
            self.addAction(action)
            self.mode_actions.append(action)
            shortcut = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            self.mode_buttons.button(index).setToolTip(f"{name} ({shortcut})")
        self.open_action = QAction(self)
        self.open_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        self.open_action.triggered.connect(self.open_in_other_mode)
        self.addAction(self.open_action)
        about = QAction(f"About {NAME}", self)
        about.setMenuRole(QAction.MenuRole.AboutRole)
        about.triggered.connect(lambda: QMessageBox.about(self, NAME, ABOUT))
        # One program, one window about it.
        calculator.help_menu.removeAction(calculator.about_action)
        self.updates = Updates(self, VERSION)
        check = QAction("Check for Updates…", self)
        check.setMenuRole(QAction.MenuRole.NoRole)
        check.triggered.connect(self.updates.check)
        calculator.help_menu.addActions([check, about])
        # Quit ends the whole program, not the calculator inside it.
        calculator.quit_action.triggered.disconnect()
        calculator.quit_action.triggered.connect(self.close)
        # These act on the calculator, so they rest while Canvas is shown.
        self.calculator_actions = [
            action
            for menu in (calculator.file_menu, calculator.view_menu, calculator.help_menu)
            for action in menu.actions()
            if action not in (calculator.quit_action, check, about) and not action.isSeparator()
        ] + [calculator.calculate_action]
        self.resting: list[QAction] = []
        self.canvas_actions = []
        firsts = {}
        for menu_name, text, shortcut, button in CANVAS_ACTIONS:
            menu = getattr(calculator, f"{menu_name}_menu")
            first = firsts.setdefault(menu_name, menu.actions()[0])
            action = QAction(text, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda _checked=False, name=button: self._press(name))
            menu.insertAction(first, action)
            self.canvas_actions.append(action)

    # ---- modes ----

    @property
    def mode(self) -> int:
        return self.stack.currentIndex()

    def set_mode(self, mode: int) -> None:
        if mode == CANVAS:
            self._load_canvas()
        self.stack.setCurrentIndex(mode)
        self.mode_buttons.button(mode).setChecked(True)
        for index, action in enumerate(self.mode_actions):
            action.setChecked(index == mode)
        if mode == CANVAS and not self.resting:
            self.resting = [action for action in self.calculator_actions if action.isEnabled()]
            for action in self.resting:
                action.setEnabled(False)
        elif mode == INTEGRAL:
            for action in self.resting:
                action.setEnabled(True)
            self.resting = []
        # Each mode has its own entries in the menus.
        for action in self.calculator_actions:
            action.setVisible(mode == INTEGRAL)
        for action in self.canvas_actions:
            action.setVisible(mode == CANVAS)
            action.setEnabled(mode == CANVAS)
        self._notice()
        self._show_restore()
        self.copy_button.setVisible(mode == INTEGRAL)
        self.open_button.setText(OPEN_IN[mode])
        self.open_action.setText(OPEN_IN[mode])
        self._show_open()
        (self.canvas if mode == CANVAS else self.calculator.calculator).setFocus()
        # Windows of the calculator belong to its mode.
        keyboard = self.calculator.math_keyboard
        if mode == CANVAS and keyboard is not None and keyboard.isVisible():
            self.calculator.math_keyboard_action.setChecked(False)

    def _press(self, name: str) -> None:
        """A button of Canvas's page."""
        self.canvas.page().runJavaScript(f"document.getElementById({json.dumps(name)})?.click()")

    # ---- one integral in both modes ----

    def _canvas_chosen(self, chosen: bool) -> None:
        self.canvas_chosen = chosen
        self._show_open()

    def _show_open(self) -> None:
        possible = self.mode == INTEGRAL or self.canvas_chosen
        tip = {
            INTEGRAL: "Put this integral on the sheet",
            CANVAS: "Solve the selected integral in the calculator"
            if possible
            else "Select an integral on the sheet first",
        }[self.mode]
        for item in (self.open_button, self.open_action):
            item.setEnabled(possible)
            item.setToolTip(tip)

    def open_in_other_mode(self) -> None:
        if self.mode == CANVAS:
            self.canvas.page().runJavaScript(
                f"JSON.stringify({CHOSEN_INTEGRAL})", self._open_in_integral
            )
            return
        request = self.calculator.chosen_integral()
        if request is None:
            self.calculator.status_label.setText(self.calculator.input_error)
            return
        self.set_mode(CANVAS)
        code = f"openIntegral({json.dumps(request)}); 1"
        if (before := self.calculator.came_from_canvas()) is not None:
            # Going back with the same integral adds no second line, however it is written.
            same = json.dumps(json.dumps(before, separators=(",", ":"), ensure_ascii=False))
            code = f"if (JSON.stringify({CHOSEN_INTEGRAL}) !== {same}) {code}"
        if self.ready:
            self.canvas.page().runJavaScript(code)
        else:
            self.pending.append(code)

    def _open_in_integral(self, text: str | None) -> None:
        request = json.loads(text or "null")
        if request and self.mode == CANVAS:
            self.set_mode(INTEGRAL)
            if self.calculator.calculator.worker_running:
                self.calculator.status_label.setText(
                    "Finish or cancel this calculation before importing."
                )
                return
            self.calculator.open_integral(request)

    # ---- files and settings ----

    def _save_download(self, request: QWebEngineDownloadRequest) -> None:
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        start = str(Path(folder) / request.downloadFileName())
        chosen, _kind = QFileDialog.getSaveFileName(self, "Save Graph", start, "PNG (*.png)")
        if not chosen:
            request.cancel()
            return
        path = Path(chosen)
        request.setDownloadDirectory(str(path.parent))
        request.setDownloadFileName(path.name)
        request.accept()

    def _restore(self) -> None:
        self.resize(1440, 900)
        mode = INTEGRAL
        if self.settings is not None:
            if geometry := self.settings.value("geometry"):
                self.restoreGeometry(geometry)
            mode = CANVAS if self.settings.value("studio_mode") == MODES[CANVAS] else INTEGRAL
            with contextlib.suppress(ValueError, TypeError):
                saved = json.loads(self.settings.value("studio_drafts", "{}"))
                for key in ("current", "previous"):
                    data = saved.get(key) if isinstance(saved, dict) else None
                    if isinstance(data, dict) and all(isinstance(v, str) for v in data.values()):
                        if key == "current":
                            self.calculator.load_inputs(data)
                        else:
                            self.calculator.draft = data
        self.set_mode(mode)

    def _keep_drafts(self) -> None:
        drafts = {"previous": self.calculator.draft}
        if self.calculator.unfinished():
            drafts["current"] = self.calculator.inputs()
        text = json.dumps(drafts)
        if text != self.kept_drafts:
            self.kept_drafts = text
            self.settings.setValue("studio_drafts", text)
            self.settings.sync()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.closing = True
        self.loading.stop()
        if self.settings is not None:
            self.calculator.graph_action.setChecked(False)
            self.settings.setValue("columns", self.calculator.workspace.saveState())
            self.settings.setValue("rows", self.calculator.panels.saveState())
            self.keeper.stop()
            self._keep_drafts()
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("studio_mode", MODES[self.mode])
        # The page saves 0.4 s after a change; this does not wait for that.
        done: list = [] if self.canvas_loaded else [True]
        self.canvas.page().runJavaScript("window.saver?.now(); true", done.append)
        deadline = QDeadlineTimer(1000)
        while not done and not deadline.hasExpired():
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        self.calculator.close()
        super().closeEvent(event)
