"""Connects the FriCAS of the site to Python outside the browser, with Node.js."""

from __future__ import annotations

import atexit
import json
import shutil
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "web" / "tests" / "fricas-host.mjs"


def connect() -> bool:
    """False when there is no Node.js."""
    import fricas_session

    node = shutil.which("node")
    if node is None:
        return False
    process = subprocess.Popen(
        [node, str(HOST)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )

    def close():
        process.stdin.close()
        process.stdout.close()
        process.wait(5)

    def run(line, seconds):
        process.stdin.write(json.dumps([line, seconds]) + "\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())

    atexit.register(close)
    fricas_session.connect(run)
    return True
