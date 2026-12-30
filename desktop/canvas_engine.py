"""The desktop engine for the Canvas page: SymPy, the Rubi rules, FriCAS and Giac.

It runs as separate processes (canvas_worker.py), one for each solver of the page, so
that a calculation can be stopped.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import secrets
import subprocess
import threading
import time

from studio_paths import engine_command

# A page asks for its processes this often (canvas_port.js), or less often
# when it is in the background. A process nobody asks for is ended.
FORGOTTEN_SECONDS = 180
MOST_PROCESSES = 12


class Gone(LookupError):
    """The process was stopped or has ended."""


class _Process:
    def __init__(self, command: list[str], environment: dict[str, str]):
        self.numbers = itertools.count(1)
        self.waiting: dict[int, list] = {}
        self.changed = threading.Condition()
        self.ended = False
        self.used = time.monotonic()
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=environment,
            text=True,
            encoding="utf-8",
            # Its helpers (FriCAS, Giac) can then be ended together with it.
            start_new_session=True,
        )
        self.listener = threading.Thread(target=self._listen, daemon=True)
        self.listener.start()

    def _listen(self) -> None:
        try:
            with self.process.stdout as output:
                for line in output:
                    with contextlib.suppress(ValueError):
                        reply = json.loads(line)
                        with self.changed:
                            self.waiting[reply["id"]] = reply
                            self.changed.notify_all()
        finally:
            with self.changed:
                self.ended = True
                self.changed.notify_all()

    def call(self, name: str, args: list):
        number = next(self.numbers)
        with self.changed:
            if self.ended:
                raise Gone
            self.process.stdin.write(json.dumps({"id": number, "name": name, "args": args}) + "\n")
            self.process.stdin.flush()
            while number not in self.waiting:
                if self.ended:
                    raise Gone
                self.used = time.monotonic()
                self.changed.wait(5)
            self.used = time.monotonic()
            return self.waiting.pop(number)

    def stop(self) -> None:
        with contextlib.suppress(OSError):
            os.killpg(self.process.pid, 9)
        with contextlib.suppress(OSError):
            self.process.stdin.close()
        self.process.wait()
        self.listener.join()


class DesktopEngine:
    def __init__(self):
        self.processes: dict[str, _Process] = {}
        self.lock = threading.Lock()
        self.command = engine_command()
        self.environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        self._cleaner: threading.Thread | None = None

    def start(self) -> str:
        process = _Process(self.command, self.environment)
        name = secrets.token_urlsafe(16)
        with self.lock:
            if self._cleaner is None:
                self._cleaner = threading.Thread(target=self._clean_up, daemon=True)
                self._cleaner.start()
            oldest = sorted(self.processes, key=lambda item: self.processes[item].used)
            spare = [self.processes.pop(item) for item in oldest[: -MOST_PROCESSES + 1]]
            self.processes[name] = process
        for old in spare:
            old.stop()
        return name

    def call(self, name: str, function: str, args: list):
        with self.lock:
            process = self.processes.get(name)
        if process is None:
            raise Gone
        return process.call(function, args)

    def keep(self, names: list[str]) -> None:
        with self.lock:
            for name in names:
                if name in self.processes:
                    self.processes[name].used = time.monotonic()

    def stop(self, name: str) -> None:
        with self.lock:
            process = self.processes.pop(name, None)
        if process:
            process.stop()

    def stop_all(self) -> None:
        for name in list(self.processes):
            self.stop(name)

    def _clean_up(self) -> None:
        while True:
            time.sleep(10)
            now = time.monotonic()
            for name, process in list(self.processes.items()):
                if process.ended or now - process.used > FORGOTTEN_SECONDS:
                    self.stop(name)
