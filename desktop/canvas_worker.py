"""An engine for Canvas in a process of its own (canvas_engine.py starts it).

Reads one JSON object per line, {id, name, args}, and answers {id, value} or
{id, error}. The functions are those of solve_api, which the website uses too, on the
desktop engine: with processes for SymPy, FriCAS and Giac.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import sys
import threading

FUNCTIONS = (
    "start exact fallback numerical compare recognize alternatives methods exact_points "
    "check_with_fricas"
).split()


def _functions() -> dict:
    import calculation
    import engine_choice
    import solve_api
    import web_api
    from i18n import ui_text
    from symbolic_methods import SYMBOLIC_TIMEOUT_SECONDS

    # Only with a limit of its own does the engine try the other ways, and the number,
    # when one way takes too long.
    web_api.ENGINE_SECONDS = SYMBOLIC_TIMEOUT_SECONDS
    build_record = calculation.build_record

    def detailed(path, result, context):
        record = build_record(path, result, context)
        if path == "numerical":
            # Then the summary says how many pieces of which size were used.
            record["mode"] = "complex"
        return record

    calculation.build_record = detailed

    def labels() -> dict:
        texts = {key: text for key, text in ui_text("English").items() if isinstance(text, str)}
        return {**solve_api.labels(), **texts}

    def engines() -> list:
        return [
            {"id": engine, "name": engine_choice.ENGINE_NAMES[engine]}
            for engine in engine_choice.SYMBOLIC_ENGINES
            if engine_choice.engine_available(engine)
        ]

    return {
        **{name: getattr(solve_api, name) for name in FUNCTIONS},
        "labels": labels,
        "engines": engines,
        "preload": _warm_up,
        "ping": lambda: web_api.THEME_NAME,
    }


def _warm_up(*_) -> bool:
    import fricas_session
    import symbolic_service

    fricas_session.warm_up_fricas()
    symbolic_service.warm_up()
    return True


def main() -> None:
    # Whatever the engine prints must not get between the answers.
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    requests: queue.Queue = queue.Queue()

    def listen() -> None:
        for line in sys.stdin:
            requests.put(json.loads(line))
        # The app is gone.
        with contextlib.suppress(Exception):
            import fricas_session

            fricas_session.stop_fricas()
        os._exit(0)

    threading.Thread(target=listen, daemon=True).start()
    functions = _functions()
    while True:
        request = requests.get()
        try:
            reply = {"value": functions[request["name"]](*request["args"])}
            text = json.dumps({"id": request["id"], **reply}, allow_nan=False)
        except Exception as error:
            text = json.dumps({"id": request["id"], "error": f"{type(error).__name__}: {error}"})
        answers.write(text + "\n")
        answers.flush()
