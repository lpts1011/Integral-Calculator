"""The Canvas page inside the app: the website's own page, with the engine of this computer.

The page is the built site (web/build.py). Its compute.js looks for a provider of
engines; canvas_port.js is one that asks this server, and canvas_engine.py runs them.
"""

from __future__ import annotations

import fcntl
import functools
import json
import os
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from canvas_engine import DesktopEngine, Gone
from studio_paths import CALCULATOR, FROZEN, INSIDE, REPOSITORY, SITE

PORT_SCRIPT = INSIDE / "canvas_port.js"
# The functions of canvas_worker.py that the page may call.
ALLOWED = frozenset(
    "labels methods engines preload ping start exact fallback numerical compare recognize "
    "alternatives check_with_fricas exact_points".split()
)
LARGEST_REQUEST = 1_000_000


class Handler(SimpleHTTPRequestHandler):
    server_version = "IntegralStudio"
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
        ".svg": "image/svg+xml",
        ".webmanifest": "application/manifest+json",
        ".woff2": "font/woff2",
    }

    def do_GET(self) -> None:
        if self.path.partition("?")[0] != "/compute.js":
            super().do_GET()
            return
        # The site's own script takes the engine of this computer when there is one.
        body = PORT_SCRIPT.read_bytes() + (Path(self.directory) / "compute.js").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/javascript")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _from_our_page(self) -> bool:
        """Other web pages can send requests to this address too; theirs are refused."""
        host = self.headers.get("Host", "")
        port = self.server.server_address[1]
        return (
            host in {f"127.0.0.1:{port}", f"localhost:{port}"}
            and self.headers.get("Origin") == f"http://{host}"
            and self.headers.get_content_type() == "application/json"
        )

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if not self._from_our_page() or not 0 < length <= LARGEST_REQUEST:
            self._answer(403, {"error": "Only the Canvas page can use this."})
            return
        try:
            request = json.loads(self.rfile.read(length))
            status, answer = self._desktop(self.path.removeprefix("/desktop/"), request)
        except (ValueError, KeyError, TypeError, AttributeError):
            status, answer = 400, {"error": "This request cannot be read."}
        except (Gone, OSError):
            status, answer = 410, {"error": "The engine was stopped."}
        self._answer(status, answer)

    def _desktop(self, action: str, request: dict) -> tuple[int, dict]:
        desktop = self.server.engine
        if action == "start":
            return 200, {"id": desktop.start()}
        if action == "call":
            if request["name"] not in ALLOWED:
                raise ValueError
            return 200, desktop.call(request["id"], request["name"], list(request["args"]))
        if action == "keep":
            desktop.keep(list(request["ids"]))
            return 200, {}
        if action == "stop":
            desktop.stop(request["id"])
            return 200, {}
        return 404, {"error": "There is no such function."}

    def _answer(self, status: int, answer: dict) -> None:
        body = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self) -> None:
        if self.path.partition("?")[0].endswith(".whl"):
            # The name holds the version, so the file never changes. Asking again
            # makes WebKit check the hash of the empty answer "not modified" and fail.
            self.send_header("Cache-Control", "max-age=31536000, immutable")
        else:
            # The browser asks each time, so an updated file is never missed.
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # The default of 5 drops connections when several pages open at once.
    request_queue_size = 128

    def __init__(self, port: int = 0):
        super().__init__(("127.0.0.1", port), functools.partial(Handler, directory=str(SITE)))
        self.engine = DesktopEngine()

    def handle_error(self, request, client_address) -> None:
        # A closed page drops its downloads; that is expected.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def _newest(*folders: Path) -> float:
    skipped = {"tests", "dist", "node_modules", "__pycache__", "build", ".pyodide-cache"}
    newest = 0.0
    for folder in folders:
        for path, names, files in folder.walk():
            names[:] = [name for name in names if name not in skipped]
            newest = max([newest, *((path / name).stat().st_mtime for name in files)])
    return newest


def build_site() -> None:
    """From the source the site is built when it is missing or older than its files."""
    SITE.parent.mkdir(exist_ok=True)
    with (SITE.parent / "site.lock").open("w") as lock:
        # Two tests may start at the same moment.
        fcntl.flock(lock, fcntl.LOCK_EX)
        # Written last, so that an interrupted build is not taken for a whole one.
        stamp = SITE.parent / "site.done"
        sources = (REPOSITORY / "web", REPOSITORY / "LICENSES", CALCULATOR)
        newest = max(_newest(*sources), (REPOSITORY / "VERSION").stat().st_mtime)
        if SITE.exists() and stamp.exists() and stamp.stat().st_mtime > newest:
            return
        started = time.time()
        build = [sys.executable, str(REPOSITORY / "web" / "build.py"), "--out", str(SITE)]
        subprocess.run(build, check=True, stdout=subprocess.DEVNULL)
        stamp.touch()
        # What changed during the build is built next time.
        os.utime(stamp, (started, started))


class CanvasServer:
    def __init__(self, port: int = 0):
        """Any free port will do: what Canvas saves is in a file (canvas_storage.py)."""
        if not FROZEN:
            build_site()
        self.server = Server(port)
        self.engine = self.server.engine
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/canvas/"
        threading.Thread(target=self.server.serve_forever, name="canvas", daemon=True).start()

    def stop(self) -> None:
        self.engine.stop_all()
        self.server.shutdown()
        self.server.server_close()


def main() -> None:
    """Serves the page for a browser; the tests use it: python canvas_server.py 8798"""
    server = CanvasServer(int(sys.argv[1]))
    print(server.address, flush=True)
    try:
        threading.Event().wait()
    finally:
        server.stop()


if __name__ == "__main__":
    main()
