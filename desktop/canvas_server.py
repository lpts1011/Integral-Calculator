"""IntegralCanvas's own server (serve.py), running inside the app.

Its engine processes are this program itself, so nothing outside the app is needed.
"""

from __future__ import annotations

import functools
import os
import sys
import threading

from studio_paths import CALCULATOR, CANVAS, FROZEN, engine_command

# Any free port will do: what Canvas saves is in a file (canvas_storage.py).
PORT = 0


class CanvasServer:
    def __init__(self, port: int = PORT):
        if str(CANVAS) not in sys.path:
            sys.path.append(str(CANVAS))
        import desktop_engine
        import serve

        class OwnEngine(desktop_engine.DesktopEngine):
            def _find(self) -> bool:
                self.command = engine_command()
                self.environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
                if not FROZEN:
                    runtime = desktop_engine._fricas_runtime(CALCULATOR.parent)
                    if runtime:
                        self.environment["INTEGRAL_CALCULATOR_FRICAS_RUNTIME"] = str(runtime)
                return True

        self.engine = serve.desktop = OwnEngine()
        if not FROZEN:
            serve.pack_engine()
        handler = functools.partial(serve.Handler, directory=str(serve.WEB))
        self.server = serve.Server(("127.0.0.1", port), handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/"
        threading.Thread(target=self.server.serve_forever, name="canvas", daemon=True).start()

    def stop(self) -> None:
        self.engine.stop_all()
        self.server.shutdown()
        self.server.server_close()


def _rule_fallback(path, context):
    """Canvas retries the rule stage on a spare worker after an exact timeout."""
    import calculation
    import integral_dispatcher as dispatcher
    import rule_answers

    rules = dispatcher._RulesBeside([], context, rule_answers.SECONDS, None)
    if not context["lower"]:
        return dispatcher._own_antiderivative(rules, calculation.no_closed_form(context))
    return dispatcher._own_value(path, context, rules)


def run_engine_worker() -> None:
    """What `--engine-worker` does: IntegralCanvas's native_worker on this app's engine."""
    import importlib.util

    path = CANVAS / "python" / "native_worker.py"
    spec = importlib.util.spec_from_file_location("native_worker", path)
    worker = importlib.util.module_from_spec(spec)
    sys.modules["native_worker"] = worker
    spec.loader.exec_module(worker)
    sys.argv = [str(path), str(CALCULATOR)]
    # web_api.fallback expects the browser dispatcher's own_answer entry point.
    sys.path.insert(0, str(CALCULATOR))
    import integral_dispatcher

    integral_dispatcher.own_answer = _rule_fallback
    worker.main()
