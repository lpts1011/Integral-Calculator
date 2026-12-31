"""Uses both modes as a person would, without a visible window, and writes a report."""

from __future__ import annotations

import json
import os
import time
import traceback
from pathlib import Path


class Check:
    def __init__(self):
        from PySide6.QtWidgets import QApplication
        from qt_style import configure_application
        from studio_window import NAME, StudioWindow

        self.app = QApplication.instance() or QApplication(["self-test"])
        configure_application(self.app)
        self.app.setApplicationName(NAME)
        # Without settings nothing of the user is read or changed.
        from canvas_server import CanvasServer

        self.window = StudioWindow(settings=None, server=CanvasServer(port=0))
        self.window.resize(1440, 930)
        self.window.show()
        self.found: dict[str, object] = {}

    def wait(self, ready, seconds: float, what: str):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            if value := ready():
                return value
            time.sleep(0.01)
        raise AssertionError(f"{what}: nothing after {seconds} s")

    def script(self, code: str):
        got: list = []
        self.window.canvas.page().runJavaScript(code, got.append)
        self.wait(lambda: got, 10, code[:60])
        return got[0]

    def script_until(self, code: str, seconds: float, what: str):
        return self.wait(lambda: self.script(code), seconds, what)

    def type(self, text: str) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        target = self.window.canvas.focusProxy()
        for part in text.split("\n"):
            if part:
                QTest.keyClicks(target, part, delay=15)
            if part is not text.split("\n")[-1]:
                QTest.keyClick(target, Qt.Key.Key_Return)

    def picture(self, path: Path) -> None:
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            self.app.processEvents()
        self.window.grab().save(str(path))

    def integral_mode(self, folder: Path) -> None:
        from studio_window import INTEGRAL

        self.window.set_mode(INTEGRAL)
        calculator = self.window.calculator
        tab = calculator.calculator
        self.wait(lambda: tab.function.get_text() is not None, 10, "the editor")
        for name, function, lower, upper, wanted in (
            ("definite", "x^2", "0", "1", "1/3"),
            ("critical", "x^(-99/100)", "0", "1", "100"),
            ("oscillatory", "sin(1/x)/x", "0", "1", "Si(1)"),
            ("slow_decay", "exp(-x/10000000000)", "0", "inf", "10000000000"),
            ("divergent", "1/x", "-1", "1", ""),
            ("fricas_or_giac", "sqrt(tan(x))", "", "", "log"),
        ):
            before = calculator.last_record
            tab.set_function_text(function)
            tab.lower.set_text(lower)
            tab.upper.set_text(upper)
            tab.calculate()
            record = self.wait(
                lambda before=before: (
                    calculator.last_record
                    if calculator.last_record is not before and not tab.worker_running
                    else None
                ),
                40,
                name,
            )
            if wanted not in str(record.get("raw")):
                raise AssertionError(f"{name}: {record.get('raw')}")
            if name == "slow_decay" and record["analysis"]["convergence"] != "convergent":
                raise AssertionError(record["analysis"])
            if name == "divergent":
                if record["raw_type"] != "divergent" or record["principal_value"]["raw"] != "0":
                    raise AssertionError("1/x: expected divergence and principal value zero")
                self.found["integral_principal_value"] = "0"
            if name == "critical":
                if record["raw"] != "100":
                    raise AssertionError(record["raw"])
                tab.compare_engines()
                self.wait(lambda: not tab.worker_running, 35, "engine comparison")
                dialog = next(iter(tab.m_setComparisons))
                answers = [dialog.table.item(row, 1).text() for row in range(4)]
                if answers != ["100"] * 4 or "4 engines agree" not in dialog.summary.text():
                    raise AssertionError((answers, dialog.summary.text()))
                self.found["integral_comparison"] = answers
                dialog.close()
            if name == "definite":
                state = self.wait(
                    lambda record=record: (record.get("fricas_check") or {}).get("state"),
                    30,
                    "FriCAS",
                )
                if state != "agrees":
                    raise AssertionError(f"FriCAS: {state}")
            self.found[f"integral_{name}"] = str(record.get("raw"))[:60]
            if name == "divergent":
                self.found["integral_divergent"] = record["raw_type"]
            if name in ("critical", "definite", "fricas_or_giac"):
                self.picture(folder / f"integral_{name}.png")

    def packaged_parts(self, folder: Path) -> None:
        """Loaded only when they are used, so a build can lack them without anyone noticing."""
        import studio_plot
        from PySide6.QtNetwork import QSslSocket

        plot = self.window.calculator.plot_widget
        ask = studio_plot.QFileDialog.getSaveFileName
        try:
            for ending, start in ((".png", b"\x89PNG"), (".svg", b"<?xml"), (".pdf", b"%PDF")):
                path = folder / f"saved plot{ending}"
                path.unlink(missing_ok=True)
                studio_plot.QFileDialog.getSaveFileName = lambda *_, path=path: (str(path), "")
                plot.save_figure()
                if not path.read_bytes().startswith(start):
                    raise AssertionError(f"the graph as {ending}")
        finally:
            studio_plot.QFileDialog.getSaveFileName = ask
        if not QSslSocket.supportsSsl():
            raise AssertionError("no secure connection for Check for Updates")
        self.found["graph_files"] = 3

    def canvas_mode(self, folder: Path) -> None:
        from studio_window import CANVAS, DESKTOP_GRAY

        if self.window.canvas_loaded:
            raise AssertionError("Canvas was loaded before it was wanted")
        self.window.set_mode(CANVAS)
        self.script_until("document.body?.dataset.engine === 'ready'", 40, "Canvas")
        engine = self.script_until("document.body.dataset.runs", 40, "engine")
        if engine != "app":
            raise AssertionError(engine)
        background = self.script("getComputedStyle(document.body).getPropertyValue('--bg').trim()")
        if {background, self.window.calculator.theme["bg"]} != {DESKTOP_GRAY}:
            raise AssertionError(f"Palette: {background}, {self.window.calculator.theme}")
        self.found["palette"] = background
        self.window.canvas.setFocus()
        self.script(
            "document.querySelector('#lines math-field')"
            ".shadowRoot.querySelector('.ML__keyboard-sink').focus(); 1"
        )
        self.type("a=2\nx^2+y^2=a^2\n")
        self.script(
            "sheet.edit(sheet.selected, ''); sheet.insert(sheet.lines.at(-1).id,"
            " '\\\\int_0^{a}x^2\\\\,dx'); sheet.select(sheet.lines.at(-1).id); 1"
        )
        answer = self.script_until(
            "(() => { const s = solver.state(sheet.lines.at(-1).id);"
            " return s?.fricas?.state === 'agrees' && s.result.model.exact.latex; })()",
            40,
            "answer",
        )
        if answer != r"\frac{8}{3}":
            raise AssertionError(answer)
        self.found["canvas"] = answer
        self.found["canvas_engines"] = self.script(
            "[...document.querySelector('[data-part=engine]').options].slice(1)"
            ".map((option) => option.text).join(', ')"
        )
        self.found["canvas_lines"] = self.script("JSON.stringify(sheet.lines.map((l) => l.latex))")
        self.picture(folder / "canvas.png")
        self.check_canvas_engine()

    def check_canvas_engine(self):
        """Run the same near-critical integral through Canvas and compare its engines."""
        self.script(
            r"sheet.insert(sheet.lines.at(-1).id, '\\int_0^1 x^{-99/100}\\,dx');"
            "sheet.select(sheet.lines.at(-1).id); 1"
        )
        state = "solver.state(sheet.lines.at(-1).id)"
        self.script_until(f"['done','failed'].includes({state}?.status)", 40, "Canvas power")
        exact = self.script(f"{state}?.result?.model?.exact?.latex")
        if exact != "100":
            raise AssertionError(self.script(f"JSON.stringify({state})")[:500])
        self.found["canvas_critical"] = exact
        self.script("solver.compare(sheet.lines.at(-1).id, 'engines'); 1")
        comparison = "solver.comparison(sheet.lines.at(-1).id)"
        self.script_until(f"['done','failed'].includes({comparison}?.status)", 50, "comparison")
        result = json.loads(self.script(f"JSON.stringify({comparison})"))
        rows = result.get("table", {}).get("rows", [])
        if len(rows) != 4 or any(row[1:3] != ["100", "verified"] for row in rows):
            raise AssertionError(result)
        self.found["canvas_comparison"] = rows
        self.script("solver.closeComparison(sheet.lines.at(-1).id); 1")
        self.script(
            r"sheet.insert(sheet.lines.at(-1).id, '\\int_0^1 \\frac{\\sin(1/x)}{x}\\,dx');"
            "sheet.select(sheet.lines.at(-1).id); 1"
        )
        self.script_until(f"['done','failed'].includes({state}?.status)", 40, "Canvas wave")
        wave = self.script(f"{state}?.result?.model?.exact?.latex")
        if not wave or "Si" not in wave:
            raise AssertionError(self.script(f"JSON.stringify({state})")[:500])
        numeric = self.script(f"{state}?.result?.model?.result?.latex")
        if "0.624713256428" not in numeric or r"\pm 0" in numeric:
            raise AssertionError(numeric)
        self.found["canvas_oscillatory"] = wave
        self.check_fallback()

    def check_fallback(self):
        """Exercise the spare worker directly without forcing a 20-second timeout."""
        engine = self.window.server.engine
        worker = engine.start()
        try:
            started = engine.call(
                worker, "start", [{"function": "x^2", "lower": "0", "upper": "1"}]
            )
            context = started["value"]["context"]
            reply = engine.call(worker, "fallback", [context, "exact", True])
            answer = reply["value"]["model"]["result"]["latex"]
            if "0.333333333333" not in answer:
                raise AssertionError(reply)
            self.found["canvas_fallback"] = answer
        finally:
            engine.stop(worker)

    def switching(self) -> None:
        from studio_window import CANVAS, INTEGRAL

        calculator = self.window.calculator
        titles = [action.text().replace("&", "") for action in self.window.menuBar().actions()]
        if titles != ["File", "View", "Help"] or calculator.menuWidget() is not None:
            raise AssertionError(f"menus: {titles}")
        if calculator.calculate_action.isEnabled():
            raise AssertionError("the calculator's shortcuts are awake in Canvas")
        started = time.monotonic()
        self.window.mode_actions[INTEGRAL].trigger()
        self.app.processEvents()
        self.found["switch_ms"] = round((time.monotonic() - started) * 1000)
        if not calculator.calculate_action.isEnabled():
            raise AssertionError("the calculator's shortcuts still rest")
        if "tan" not in calculator.calculator.get_function_text():
            raise AssertionError("the integral was lost")
        self.window.mode_actions[CANVAS].trigger()
        if self.window.mode != CANVAS or self.script("sheet.lines[0].latex") != "a=2":
            raise AssertionError("the sheet was lost")

    def solved_in_integral(self, before) -> str:
        calculator = self.window.calculator
        self.wait(
            lambda: (
                calculator.last_record is not before and not calculator.calculator.worker_running
            ),
            40,
            "Integral",
        )
        return str(calculator.last_record.get("raw"))

    def exchange(self) -> None:
        """One integral goes from Canvas to Integral and back, and another the other way."""
        from studio_window import CANVAS, INTEGRAL

        window, tab = self.window, self.window.calculator.calculator
        self.script("sheet.select(sheet.lines[0].id); 1")
        self.wait(lambda: not window.open_button.isEnabled(), 5, "nothing to open")
        self.script(
            r"sheet.insert(sheet.lines[0].id, 'f\\left(x\\right)=x^2+1');"
            r"sheet.select(sheet.insert(sheet.lines.at(-1).id, "
            r"'\\int_0^{a}f\\left(x\\right)\\,dx').id); 1"
        )
        self.wait(window.open_button.isEnabled, 10, "an integral to open")
        lines = self.script("sheet.lines.length")
        before = window.calculator.last_record
        window.open_button.click()
        self.wait(lambda: window.mode == INTEGRAL, 5, "Integral mode")
        if (raw := self.solved_in_integral(before)) != "14/3":
            raise AssertionError(f"from Canvas: {raw}")
        window.open_action.trigger()
        self.wait(lambda: window.mode == CANVAS, 5, "Canvas mode")
        time.sleep(0.3)
        if self.script("sheet.lines.length") != lines:
            raise AssertionError("going back added a line")
        # b is new on the sheet and gets a slider; a is 2 there already.
        for function, values, wanted, added in (
            ("b*sin(1/x)/x", "b=3", "", 2),
            ("a*x^2", "a=5", "5/3", 1),
        ):
            window.set_mode(INTEGRAL)
            tab.set_variable_text("x")
            tab.set_function_text(function)
            tab.set_parameter_text(values)
            tab.lower.set_text("0")
            tab.upper.set_text("1")
            # No integral is selected there now.
            lines = self.script("sheet.select(sheet.lines[0].id); sheet.lines.length")
            window.open_button.click()
            self.script_until(f"sheet.lines.length === {lines + added}", 10, function)
            state = "solver.state(sheet.selected)"
            self.script_until(f"{state}?.status === 'done'", 40, function)
            plain = self.script(f"{state}.result.plain")
            if wanted and plain != wanted:
                raise AssertionError(f"{function} in Canvas: {plain}")
        self.found["exchange"] = plain

    def canvas_menus(self, folder: Path) -> None:
        """The menus act on Canvas, and an answer reaches the clipboard."""
        import studio_window
        from PySide6.QtGui import QGuiApplication

        window = self.window
        actions = {action.text(): action for action in window.canvas_actions}
        if window.calculator.save_graph_action.isVisible() or not all(
            action.isVisible() and action.isEnabled() for action in actions.values()
        ):
            raise AssertionError("the menus of Canvas")
        for text, name in (
            ("History", "history"),
            ("Math Keyboard", "keyboard"),
            ("Examples", "examples"),
            ("Canvas Help", "help"),
        ):
            for wanted in ("true", "false"):
                actions[text].trigger()
                self.script_until(f"document.getElementById('{name}').open === {wanted}", 5, text)
        picture = folder / "saved graph.png"
        picture.unlink(missing_ok=True)
        ask = studio_window.QFileDialog.getSaveFileName
        studio_window.QFileDialog.getSaveFileName = lambda *_: (str(picture), "")
        try:
            actions["Save Graph…"].trigger()
            self.wait(lambda: picture.exists() and picture.stat().st_size > 1000, 10, "the graph")
        finally:
            studio_window.QFileDialog.getSaveFileName = ask
        self.script("document.querySelector('.copies button').click(); 1")
        clipboard = QGuiApplication.clipboard()
        self.wait(lambda: clipboard.text() == "5/3", 5, "the copied answer")
        # Undo gives back what New took away.
        lines = self.script("sheet.lines.length")
        actions["Clear Current Sheet…"].trigger()
        self.script_until("document.getElementById('new-question').open", 5, "New")
        self.script("document.querySelector('#new-question [value=new]').click(); 1")
        self.script_until("sheet.isEmpty", 5, "the empty sheet")
        self.script("document.getElementById('undo').click(); 1")
        self.script_until(f"sheet.lines.length === {lines}", 5, "Undo")
        actions["New Sheet"].trigger()
        self.script_until("sheet.isEmpty && !sheet.canUndo", 5, "independent sheet")
        self.script("sheet.insert(sheet.selected, 'x^2+y^2=9'); 1")
        self.script_until(
            "[...graph.traces.values()].some(t => t.segments instanceof Float64Array)",
            15,
            "Rust contour in QtWebEngine",
        )
        actions["Rename Sheet…"].trigger()
        self.script_until("document.getElementById('sheet-dialog').open", 5, "Rename")
        self.script(
            "document.getElementById('sheet-name').value='Circles';"
            "document.getElementById('sheet-ok').click(); 1"
        )
        self.script_until("document.getElementById('sheet-list').title === 'Circles'", 5, "name")
        actions["Delete Sheet…"].trigger()
        self.script_until("document.getElementById('sheet-dialog').open", 5, "Delete")
        self.script("document.getElementById('sheet-ok').click(); 1")
        self.script_until(f"sheet.lines.length === {lines}", 5, "original sheet")
        self.found["rust_graph"] = True
        self.found["canvas_menus"] = len(actions)

    def usability(self, folder: Path) -> None:
        """Check conflicts, draft recovery and the graph layout in the actual app."""
        from studio_window import CANVAS, INTEGRAL

        window = self.window
        calculator = window.calculator
        tab = calculator.calculator
        window.set_mode(INTEGRAL)
        calculator.graph_action.trigger()
        if not calculator.steps_view.isHidden() or not calculator.left_scroll.isHidden():
            raise AssertionError("Integral graph did not expand")
        calculator.graph_action.trigger()
        tab.set_function_text("a*x")
        tab.set_parameter_text("a=5")
        tab.lower.set_text("0")
        tab.upper.set_text("a")
        before = calculator.last_record
        tab.calculate()
        if self.solved_in_integral(before) != "125/2":
            raise AssertionError("Integral did not use its own parameter in the limit")
        if calculator.copies().get("Exact answer") != "125/2" or not calculator.copies().get(
            "LaTeX"
        ):
            raise AssertionError(calculator.copies())
        window.open_button.click()
        self.script_until(
            "chosenIntegral()?.upper === '5' && chosenIntegral()?.function === '5*x'",
            8,
            "the resolved integral",
        )
        state = "solver.state(sheet.selected)"
        self.script_until(f"{state}?.status === 'done'", 30, "the new answer")
        self.found["parameter_limit"] = self.script(f"{state}.result.plain")
        if self.found["parameter_limit"] != "125/2" or self.script("sheet.lines[0].latex") != "a=2":
            raise AssertionError("Canvas changed the bounds or the existing slider")
        focus = next(a for a in window.canvas_actions if a.text() == "Toggle Graph Only")
        width = "document.getElementById('graph').offsetWidth"
        original = self.script(width)
        focus.trigger()
        self.script_until(f"{width} > {original}", 5, "graph focus")
        self.picture(folder / "graph-only.png")
        focus.trigger()
        self.script_until(f"{width} === {original}", 5, "columns restored")
        window.set_mode(INTEGRAL)
        tab.set_function_text("sin(x)")
        tab.set_parameter_text("")
        tab.upper.set_text("")
        window.open_button.click()
        if window.mode != INTEGRAL or "upper" not in calculator.status_label.text():
            raise AssertionError("Missing limit was not identified")
        window.set_mode(CANVAS)
        before = calculator.last_record
        window.open_button.click()
        self.wait(lambda: window.mode == INTEGRAL, 5, "opening in Integral")
        self.solved_in_integral(before)
        self.picture(folder / "restore.png")
        window.restore_button.click()
        if (
            tab.function.get_text() != "sin(x)"
            or tab.upper.get_text()
            or tab.lower.get_text() != "0"
        ):
            raise AssertionError("The unfinished draft was lost")
        self.found["draft_restored"] = True


def run(output: str) -> int:
    path = Path(output).resolve()
    report: dict[str, object] = {"passed": False}
    check = None
    try:
        check = Check()
        check.integral_mode(path.parent)
        check.packaged_parts(path.parent)
        check.canvas_mode(path.parent)
        check.switching()
        check.exchange()
        check.canvas_menus(path.parent)
        check.usability(path.parent)
        report = {"passed": True}
    except Exception:
        report["error"] = traceback.format_exc()
    if check is not None:
        report.update(check.found)
        check.window.server.stop()
        from fricas_session import stop_fricas

        stop_fricas()
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    # Qt's web engine can hang while an invisible program ends.
    os._exit(0 if report["passed"] else 1)
