"""One run of Integral mode with its history in a folder of its own, for test_studio.py.

python tests/history.py <settings.ini> <write or read>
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
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox

    from qt_style import configure_application
    from studio_window import StudioWindow

    folder, step = Path(sys.argv[1]).parent, sys.argv[2]
    app = QApplication(sys.argv[:1])
    configure_application(app)
    settings = QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)
    window = StudioWindow(settings=settings, sheet=folder / "canvas.json")
    window.show()
    calculator = window.calculator
    tab = calculator.calculator

    def wait(ready, seconds=30):
        end = time.monotonic() + seconds
        while not ready():
            if time.monotonic() > end:
                raise SystemExit("nothing happened")
            app.processEvents()
            time.sleep(0.005)

    def rows():
        items = calculator.history_list
        return [items.item(row).text() for row in range(items.count())]

    found = {}
    if step == "write":
        for function in ("x^2", "sin(x)"):
            before = calculator.last_record
            tab.set_function_text(function)
            tab.lower.set_text("0")
            tab.upper.set_text("1")
            tab.calculate()
            wait(lambda before=before: calculator.last_record is not before)
            wait(lambda: not tab.worker_running and "FriCAS" in rows()[-1])
        calculator.reset_action.trigger()
        if tab.function.get_text():
            raise SystemExit("Reset left the function")
    found["rows"] = rows()
    if step == "read" and found["rows"]:
        calculator.refill_history_row(0)
        steps = calculator.steps_view
        fields = (tab.function, tab.lower, tab.upper)
        found["refilled"] = [field.get_text() for field in fields] + [calculator.last_record["raw"]]
        count: list = []
        while not count or not count[-1]:
            steps.web_view.page().runJavaScript(
                "document.querySelectorAll('.step-number').length", count.append
            )
            size = len(count)
            wait(lambda size=size: len(count) > size)
        found["steps"] = count[-1]
        window._copy_options()
        window.copy_menu.actions()[0].trigger()
        assert app.clipboard().text() == "1/3"
        calculator.history_list.setCurrentRow(0)
        calculator._star()
        calculator.favorites.setChecked(True)
        assert not calculator.history_list.item(0).isHidden()
        assert calculator.history_list.item(1).isHidden()
        calculator.favorites.setChecked(False)
        calculator.search.setText("sin")
        assert calculator.history_list.item(0).isHidden()
        assert not calculator.history_list.item(1).isHidden()
        calculator.search.clear()
        QMessageBox.question = lambda *args, **kwargs: QMessageBox.No
        calculator.clear_history()
        assert len(calculator.history) == 2
        QMessageBox.question = lambda *args, **kwargs: QMessageBox.Yes
        calculator.history_list.setCurrentRow(1)
        calculator._delete()
        assert len(calculator.history) == 1
        calculator.clear_history()
        found["cleared"] = len(calculator.history)
    print(json.dumps(found), flush=True)
    window.server.stop()
    from fricas_session import stop_fricas

    stop_fricas()
    # Qt's web engine can hang while an invisible program ends.
    os._exit(0)
