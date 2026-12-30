"""Integral Studio: Integral Calculator and IntegralCanvas in one window.

python integral_studio.py                      the app
python integral_studio.py --engine-worker      an engine for Canvas (canvas_server.py)
python integral_studio.py --self-test out.json checks both modes without a window
"""

from __future__ import annotations

import multiprocessing
import os
import sys
from pathlib import Path

from studio_paths import CALCULATOR, FROZEN


def _prepare() -> None:
    if not FROZEN:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(CALCULATOR))
    from local_source_paths import prefer_local_solving_source

    prefer_local_solving_source()


def main() -> int:
    if "--engine-worker" in sys.argv:
        from canvas_server import run_engine_worker

        if FROZEN:
            _prepare()
        run_engine_worker()
        return 0
    _prepare()
    if "--self-test" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
        from studio_self_test import run

        return run(sys.argv[sys.argv.index("--self-test") + 1])
    from PySide6.QtCore import QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication

    from qt_app import start_warm_up
    from qt_style import configure_application
    from studio_window import NAME, VERSION, StudioWindow

    app = QApplication(sys.argv)
    configure_application(app)
    app.setApplicationName(NAME)
    app.setApplicationVersion(VERSION)
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    window = StudioWindow(settings=QSettings("Peichi Li", NAME), sheet=Path(folder) / "canvas.json")
    window.show()
    start_warm_up()

    def stop() -> None:
        from fricas_session import stop_fricas

        window.server.stop()
        stop_fricas()

    app.aboutToQuit.connect(stop)
    return app.exec()


if __name__ == "__main__":
    # Both programs start helper processes of their own, which begin here.
    multiprocessing.freeze_support()
    raise SystemExit(main())
