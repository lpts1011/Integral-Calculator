"""Run IntegralCanvas on this computer (Python standard library only).

If Integral Calculator is there too, the page uses its engine (desktop_engine.py).

    python3 serve.py [--port 8791] [--open]

The port stays the same because the browser keeps saved work per address.
Only this computer can reach the page.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import json
import os
import signal
import sys
import urllib.request
import webbrowser
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from desktop_engine import DesktopEngine, Gone

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
ENGINE_ZIP = WEB / "engine.zip"
PYODIDE = WEB / "pyodide"
NAME = "IntegralCanvas"
# What the page loads in Pyodide (web/js/python.js), with what these depend on.
PACKAGES = ("numpy", "mpmath", "scipy")
# The functions of python/native_worker.py that the page may call.
ALLOWED = frozenset(
    "labels methods engines preload ping start exact fallback numerical compare recognize "
    "alternatives check_with_fricas exact_points".split()
)
LARGEST_REQUEST = 1_000_000
desktop = DesktopEngine()


def pack_engine() -> None:
    """Put the engine and the line reader in one file for the page, if either is newer."""
    files = [
        (path.relative_to(folder).as_posix(), path)
        for folder in (ROOT / "engine", ROOT / "python")
        for path in sorted(folder.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    ]
    newest = max(path.stat().st_mtime for _, path in files)
    if ENGINE_ZIP.exists() and ENGINE_ZIP.stat().st_mtime >= newest:
        return
    # Two servers may start at the same moment.
    partial = ENGINE_ZIP.with_suffix(f".{os.getpid()}.part")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in files:
            archive.write(path, name)
    partial.replace(ENGINE_ZIP)


def offline_files() -> dict[str, str]:
    """Every file the page needs, with a tag that changes when the file does.

    web/sw.js keeps a copy of these, so that the page opens without this server."""
    packages = json.loads((PYODIDE / "pyodide-lock.json").read_text())["packages"]
    needed, waiting = set(), list(PACKAGES)
    while waiting:
        package = packages[waiting.pop()]
        if package["file_name"] not in needed:
            needed.add(package["file_name"])
            waiting.extend(package["depends"])
    found = {}
    for path in sorted(WEB.rglob("*")):
        name = path.relative_to(WEB).as_posix()
        unused = path.parent == PYODIDE and path.suffix == ".whl" and path.name not in needed
        hidden = any(part.startswith(".") for part in Path(name).parts)
        if path.is_file() and not unused and not hidden and name != "sw.js":
            stat = path.stat()
            found[name] = f"{stat.st_size}-{stat.st_mtime_ns}"
    return found


class Handler(SimpleHTTPRequestHandler):
    server_version = NAME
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
        if self.path.partition("?")[0] != "/files.json":
            super().do_GET()
            return
        body = json.dumps(offline_files()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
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
            self._answer(403, {"error": "Only the IntegralCanvas page can use this."})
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
        if action == "state":
            return 200, {"available": desktop.available(), "reason": desktop.reason}
        if not desktop.available():
            return 503, {"error": desktop.reason}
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

    def handle_error(self, request, client_address) -> None:
        # A closed page drops its downloads; that is expected.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def already_running(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as reply:
            return reply.headers.get("Server", "").startswith(NAME)
    except OSError:
        return False


def main() -> int:
    # Closing the Terminal window or ending the program stops the engine as well.
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(0))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    handler = functools.partial(Handler, directory=str(WEB))
    try:
        server = Server(("127.0.0.1", args.port), handler)
    except OSError:
        if not already_running(url):
            print(f"Another program is using port {args.port}, so {NAME} cannot start.")
            return 1
        print(f"{NAME} is already running at {url}")
        if args.open:
            webbrowser.open(url)
        return 0
    if not (PYODIDE / "pyodide-lock.json").exists():
        print("web/pyodide is missing. README.md says how to copy it.")
        return 1
    pack_engine()
    with server, contextlib.suppress(KeyboardInterrupt):
        print(f"{NAME} is running at {url}\nClose this window to stop it.", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        finally:
            desktop.stop_all()
    return 0


if __name__ == "__main__":
    sys.exit(main())
