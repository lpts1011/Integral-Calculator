"""Keeps what Canvas saves (lines, sliders, view, history) in a file of the app.

The web engine writes its own storage late, and only for one address. Here every
change is on disk at once. The page gets `studioStorage`, which looks like the
browser's localStorage and tells each change to the app through the console.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path

PREFIX = "studio-storage:"
# Whether an integral is selected on the sheet, for the button that opens it in the calculator.
CHOSEN = "studio-chosen:"
# Text for the clipboard, from a Copy button.
COPY = "studio-copy:"
# What Studio 1.x called the sheet and its history. They stay in the file, so that an
# older version still opens its own.
FORMER = {
    "integral-canvas": "integral-studio:canvas",
    "integral-canvas-history": "integral-studio:canvas-history",
}
SCRIPT = """
window.studioStorage = (() => {
  const data = %s;
  return {
    getItem: (key) => (Object.hasOwn(data, key) ? data[key] : null),
    setItem: (key, text) => {
      data[key] = String(text);
      console.info("studio-storage:" + JSON.stringify([key, data[key]]));
    },
  };
})();
window.studioChosen = (yes) => console.info(`studio-chosen:${yes}`);
window.studioCopy = (text) => console.info(`studio-copy:${text}`);
"""


class CanvasStorage:
    def __init__(self, path: Path | None):
        """Without a path nothing is read or written."""
        self.failed = False
        self.path = path
        self.data: dict[str, str] = {}
        if path is not None:
            with contextlib.suppress(OSError, ValueError):
                saved = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    self.data = {k: v for k, v in saved.items() if isinstance(v, str)}
        for former, name in FORMER.items():
            if former in self.data:
                self.data.setdefault(name, self.data[former])

    def script(self) -> str:
        # "</" could end a script element; the rest of JSON is JavaScript.
        return SCRIPT % json.dumps(self.data).replace("</", "<\\/")

    def note(self, message: str) -> bool:
        """Takes a console message; whether it was a change to keep."""
        if not message.startswith(PREFIX):
            return False
        with contextlib.suppress(ValueError, TypeError):
            key, text = json.loads(message[len(PREFIX) :])
            self.data[str(key)] = str(text)
            self._write()
        return True

    def _write(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Never half a file, whatever happens meanwhile.
            partial = self.path.with_suffix(".part")
            partial.write_text(json.dumps(self.data), encoding="utf-8")
            os.replace(partial, self.path)
            self.failed = False
        except OSError:
            self.failed = True
