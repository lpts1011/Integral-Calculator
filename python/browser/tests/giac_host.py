"""Connects the Giac of the site to Python outside the browser, with Node.js."""

from __future__ import annotations

import atexit
import json
import shutil
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[3] / "web" / "tests" / "giac-host.mjs"


def connect() -> bool:
    """False when there is no Node.js."""
    import giac_process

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

    def run(command, seconds):
        process.stdin.write(json.dumps([command, seconds]) + "\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())

    atexit.register(close)
    giac_process.connect(run)
    return True
