"""PySide6 application entry point."""

from __future__ import annotations

import sys
import threading

from PySide6.QtWidgets import QApplication
from qt_main_window import IntegralCalculatorWindow
from qt_style import configure_application


def _warm_up_calculations() -> None:
    from symbolic_service import warm_up

    warm_up()
    from giac_engine import warm_up_giac

    # The first Giac run loads about 60 MB of libraries; do it before the
    # first calculation needs it.
    warm_up_giac()
    from fricas_session import warm_up_fricas

    # FriCAS stays running; starting it now saves about 0.7 s on first use.
    warm_up_fricas()
    import scipy.integrate  # noqa: F401
    import scipy.optimize  # noqa: F401


def start_warm_up() -> None:
    """Load calculation engines once the window is visible so first answers are fast."""
    threading.Thread(target=_warm_up_calculations, name="calculation-warm-up", daemon=True).start()


def main() -> int:
    appCalc = QApplication.instance() or QApplication(sys.argv)
    configure_application(appCalc)
    wndMain = IntegralCalculatorWindow()
    wndMain.show()
    start_warm_up()
    from fricas_session import stop_fricas

    appCalc.aboutToQuit.connect(stop_fricas)
    return appCalc.exec()


if __name__ == "__main__":
    raise SystemExit(main())
