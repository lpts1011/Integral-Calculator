"""Runs Integral Calculator's engine for desktop_engine.py.

    python native_worker.py <Integral-Calculator/python>

Reads one JSON object per line, {id, name, args}, and answers {id, value} or
{id, error}. The functions are those of solve_api, on the modules of the desktop
version instead of the copy in engine/.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import queue
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
_record: dict = {}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _functions(desktop: Path) -> dict:
    # This folder has modules of its own, which the engine must not see first.
    sys.path[:] = [str(desktop), *(p for p in sys.path if Path(p or ".").resolve() != HERE)]
    web_api = _load("web_api", HERE.parent / "engine" / "web_api.py")
    _load("derivatives", HERE / "derivatives.py")
    _load("js_printer", HERE / "js_printer.py")
    _load("exact_points", HERE / "exact_points.py")
    solve_api = _load("solve_api", HERE / "solve_api.py")
    import calculation
    import engine_choice
    import fricas_check
    from i18n import ui_text
    from symbolic_methods import SYMBOLIC_TIMEOUT_SECONDS

    def as_on_the_desktop(function):
        """With the desktop's own time limit, which web_api leaves out. Only with it does
        the engine try the other ways, and the number, when one way takes too long."""

        def limited(*args, timeout=None, **options):
            return function(*args, timeout=timeout or SYMBOLIC_TIMEOUT_SECONDS, **options)

        return limited

    calculation.auto_result = as_on_the_desktop(calculation.auto_result)
    engine_choice.engine_result = as_on_the_desktop(engine_choice.engine_result)
    build_record = calculation.build_record

    def remembered(path, result, context):
        """The record of the last result, for the comparison with FriCAS."""
        record = build_record(path, result, context)
        if path == "numerical":
            # Then the summary says how many pieces of which size were used.
            record["mode"] = "complex"
        _record.clear()
        _record.update(record)
        return record

    calculation.build_record = remembered

    def labels() -> dict:
        texts = {key: text for key, text in ui_text("English").items() if isinstance(text, str)}
        return {**solve_api.labels(), **texts}

    def engines() -> list:
        return [
            {"id": engine, "name": engine_choice.ENGINE_NAMES[engine]}
            for engine in engine_choice.SYMBOLIC_ENGINES
            if engine_choice.engine_available(engine)
        ]

    def check_with_fricas(context: dict) -> dict | None:
        """What FriCAS says about the last result (fricas_check.compare)."""
        record = dict(_record)
        answer = fricas_check.definite_answer(context)
        if answer is None:
            return None
        found = dict(fricas_check.compare(answer, record))
        # The desktop fills an empty exact result with a value that FriCAS proved.
        found["fills"] = bool(
            found.get("state") == "found"
            and found.get("text")
            and record.get("raw_type") == "unevaluated"
            and record.get("numeric_value") is not None
        )
        return found

    names = (
        "start exact fallback numerical compare recognize alternatives methods exact_points"
    ).split()
    return {
        **{name: getattr(solve_api, name) for name in names},
        "labels": labels,
        "engines": engines,
        "check_with_fricas": check_with_fricas,
        "preload": _warm_up,
        "ping": lambda: web_api.THEME_NAME,
    }


def _warm_up() -> bool:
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
        # The server is gone.
        with contextlib.suppress(Exception):
            import fricas_session

            fricas_session.stop_fricas()
        os._exit(0)

    threading.Thread(target=listen, daemon=True).start()
    functions = _functions(Path(sys.argv[1]))
    while True:
        request = requests.get()
        try:
            reply = {"value": functions[request["name"]](*request["args"])}
            text = json.dumps({"id": request["id"], **reply}, allow_nan=False)
        except Exception as error:
            text = json.dumps({"id": request["id"], "error": f"{type(error).__name__}: {error}"})
        answers.write(text + "\n")
        answers.flush()


if __name__ == "__main__":
    main()
