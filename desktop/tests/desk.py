"""Integral mode as it is used: graph, files, history, Reset and steps, for test_studio.py.

python tests/desk.py <folder>
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
    import integral_studio

    integral_studio._prepare()
    from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    import studio_calculator
    import studio_plot
    import studio_window
    from qt_style import configure_application

    folder = Path(sys.argv[1])
    studio_window.KEEP_EVERY_MS = 100
    app = QApplication(sys.argv[:1])
    configure_application(app)
    settings = QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)
    window = studio_window.StudioWindow(settings=settings, sheet=folder / "canvas.json")
    window.show()
    calculator = window.calculator
    tab, plot = calculator.calculator, calculator.plot_widget
    found = {}

    def wait(ready, what, seconds=30):
        end = time.monotonic() + seconds
        while not ready():
            if time.monotonic() > end:
                raise SystemExit(f"{what}: nothing happened")
            app.processEvents()
            time.sleep(0.005)

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def enter(function, lower="", upper=""):
        tab.set_function_text(function)
        tab.lower.set_text(lower)
        tab.upper.set_text(upper)

    def solve(*fields):
        enter(*fields)
        before = calculator.last_record
        tab.calculate()
        wait(lambda: calculator.last_record is not before and not tab.worker_running, fields)

    # ---- the graph ----
    solve("x^2", "0", "2")
    canvas = plot.canvas
    middle = QPointF(canvas.width() / 2, canvas.height() / 2)

    def turn(pixels=0, notches=0, place=middle):
        event = QWheelEvent(
            place,
            canvas.mapToGlobal(place),
            QPoint(0, pixels),
            QPoint(0, 120 * notches),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        app.sendEvent(canvas, event)

    def under(place):
        return plot.axes.transData.inverted().transform(plot._pixels(place))[0]

    def width():
        left, right = plot.axes.get_xlim()
        return right - left

    first, there = width(), under(middle)
    turn(notches=3)
    assert abs(width() / first - 0.85**3) < 1e-6, width()
    assert abs(under(middle) - there) < 1e-6, "the place under the mouse moved"
    pump(0.6)  # The curve is sampled again for the new view.
    assert abs(width() / first - 0.85**3) < 1e-6, "the view was lost"
    turn(pixels=100)
    assert width() < first * 0.85**3
    pump(0.6)
    plot.toolbar.home()
    assert abs(width() - first) < 1e-6, "Home"
    closer = width()
    for _ in range(300):
        turn(notches=5)
    assert 0 < width() < closer * 1e-4
    turn(notches=1, place=QPointF(1, 1))  # Outside the axes nothing happens.
    pump(0.4)
    solve("x^3", "0", "1")
    plot.toolbar.home()
    assert abs(width() - 1.2) < 1e-6, "Home belongs to the new graph"

    # The toolbar's own tools fill its list of views too, before the wheel does.
    plot.toolbar.push_current()
    turn(notches=1)
    assert abs(width() - 1.2 * 0.85) < 1e-6, "zoom after Pan"
    plot.toolbar.home()
    # A slider shows another function before the calculation ends.
    plot.preview("3*x**2", 0.0, 1.0)
    assert plot.value_at(0.5) == 0.75
    solve("x^3", "0", "1")

    def point(x, y):
        across, up = plot.axes.transData.transform((x, y))
        ratio = canvas.device_pixel_ratio
        return QPoint(round(across / ratio), round(canvas.height() - up / ratio))

    QTest.mouseMove(canvas, point(0.5, 0.3))
    pump(0.1)
    found["readout"] = plot.readout.text
    assert plot.readout.isVisible() and plot.readout.dot
    window.grab().save(str(folder / "readout.png"))
    QTest.mouseMove(canvas, QPoint(2, 2))
    pump(0.1)
    assert not plot.readout.isVisible()

    # ---- files ----
    ask = studio_plot.QFileDialog.getSaveFileName
    sizes = {}
    for name, kind, wanted in (
        ("a.png", "", "a.png"),
        ("b", "SVG drawing (*.svg)", "b.svg"),
        ("c.pdf", "", "c.pdf"),
    ):
        studio_plot.QFileDialog.getSaveFileName = lambda *_, n=name, k=kind: (str(folder / n), k)
        calculator.save_graph_action.trigger()
        sizes[wanted] = (folder / wanted).read_bytes()[:5].decode("latin-1")
    studio_plot.QFileDialog.getSaveFileName = lambda *_: ("", "")
    plot.toolbar._actions["save_figure"].trigger()
    studio_plot.QFileDialog.getSaveFileName = ask
    found["files"] = sizes

    # ---- history ----
    found["rows"] = calculator.history_list.count()
    calculator.history_list.setCurrentRow(0)
    calculator._star()
    solve("x^2", "0", "2")
    assert len(calculator.history) == calculator.history_list.count() == 2
    assert calculator.history[-1]["func"] == "x^2" and calculator.history[-1]["favorite"]
    studio_calculator.MOST_KEPT = 3
    for power in (4, 5, 6):
        solve(f"x^{power}", "0", "1")
    kept = [(record["func"], bool(record.get("favorite"))) for record in calculator.history]
    assert kept == [("x^2", True), ("x^5", False), ("x^6", False)], kept
    assert calculator.history_list.count() == 3
    for record in calculator.history:
        record["favorite"] = True
    solve("x^8", "0", "1")
    assert calculator.history[-1]["func"] == "x^8", "the newest one stays"
    calculator.history_list.setCurrentRow(1)
    for _ in range(2):
        calculator.history.pop(1)
        calculator.history_list.takeItem(1)
    calculator._save_history()
    found["saved"] = len(json.loads((folder / "integral-history.json").read_text())["records"])

    # ---- Reset, Restore draft, and what a crash leaves ----
    enter("x^7", "0", "3")
    wait(lambda: "x^7" in str(settings.value("studio_drafts")), "the unfinished input is kept")
    assert "x^7" in (folder / "settings.ini").read_text()
    rows = len(calculator.history)
    before = calculator.last_record
    tab.calculate()
    assert tab.worker_running
    calculator.reset_action.trigger()
    assert not tab.function.get_text()
    wait(lambda: not tab.worker_running, "the calculation stops")
    pump(1.5)
    assert calculator.last_record is None and len(calculator.history) == rows, "it came back"
    assert window.restore_button.isVisible()
    window.restore_button.click()
    found["restored"] = [f.get_text() for f in (tab.function, tab.lower, tab.upper)]
    assert not window.restore_button.isVisible()
    calculator.apply_example({"function": "sin(x)", "lower": "0", "upper": "pi"})
    calculator.apply_example({"function": "cos(x)", "lower": "0", "upper": "1"})
    assert calculator.draft["function"] == "x^7", calculator.draft

    # ---- the steps ----
    solve("x*exp(x)")
    wait(lambda: calculator.result_workspace.model["steps_state"] == "available", "steps")
    calculator.steps_action.trigger()
    steps = calculator.steps_window
    assert steps.isVisible() and steps.copy_button.isEnabled()

    def page(code):
        got = []
        steps.view.web_view.page().runJavaScript(code, got.append)
        wait(lambda: got, code)
        return got[0]

    wait(lambda: page("document.querySelectorAll('.step math-field').length") > 1, "formulas")
    pump(0.8)
    steps.grab().save(str(folder / "steps.png"))
    steps.copy_button.click()
    wait(lambda: steps.told.text() == "Steps copied.", "the copy")
    found["steps"] = app.clipboard().text()
    pale = "document.body.classList.contains('stale')"
    enter("x*exp(2*x)")
    tab._check_stale()  # As typing does.
    wait(lambda: page(pale), "the open window says that the input has changed")
    enter("x*exp(x)")
    tab._check_stale()  # As typing does.
    wait(lambda: not page(pale), "and that it is the same again")
    solve("x^2", "0", "1")  # The open window follows the next result.
    wait(
        lambda: (
            "x^{2}"
            in page(
                "document.body.innerHTML + JSON.stringify("
                "window.resultWorkspace.snapshot().model.steps)"
            )
        ),
        "next steps",
    )
    steps.close()

    print(json.dumps(found), flush=True)
    window.server.stop()
    from fricas_session import stop_fricas

    stop_fricas()
    # Qt's web engine can hang while an invisible program ends.
    os._exit(0)
