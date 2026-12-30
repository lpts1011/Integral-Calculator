"""One run of the app with saved settings in a folder of its own, for test_studio.py.

python tests/session.py <settings.ini> <step>
"""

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
    from PySide6.QtWidgets import QApplication

    import studio_window
    from qt_style import configure_application

    settings_path, step = sys.argv[1:3]
    app = QApplication(sys.argv[:1])
    configure_application(app)
    settings = QSettings(settings_path, QSettings.Format.IniFormat)
    sheet = Path(settings_path).with_name("canvas.json")
    window = studio_window.StudioWindow(settings=settings, sheet=sheet)
    window.show()

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def script(code):
        got = []
        window.canvas.page().runJavaScript(code, got.append)
        end = time.monotonic() + 10
        while not got and time.monotonic() < end:
            pump(0.02)
        return got[0] if got else None

    if step == "write":
        window.calculator.calculator.set_function_text("sin(x)")
        window.set_mode(studio_window.CANVAS)
    else:
        assert window.calculator.calculator.function.get_text() == "sin(x)"
    end = time.monotonic() + 20
    while script("document.body?.dataset.ready") != "true" and time.monotonic() < end:
        pump(0.1)
    if step == "write":
        script("sheet.insert(sheet.lines[0].id, 'y=x^3'); 1")
        script("document.getElementById('add-sheet').click(); 1")
        script("sheet.insert(sheet.selected, 'y=x^2'); sheet.move(sheet.lines[1].id, 0); 1")
    else:
        assert script("document.getElementById('sheet-list').length") == 2
        assert script("sheet.lines[0].latex") == "y=x^2"
        script(
            "const picker = document.getElementById('sheet-list');"
            "picker.selectedIndex = 0; picker.dispatchEvent(new Event('change')); 1"
        )
    print(window.mode, script("JSON.stringify(sheet.lines.map((l) => l.latex))"))
    window.close()
    window.server.stop()
    app.quit()
    # As in the app: the window and its web page end before the program does.
    sys.stdout.flush()
    os._exit(0)
