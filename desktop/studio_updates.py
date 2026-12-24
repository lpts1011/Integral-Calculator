"""Help > Check for Updates. Asks GitHub for the latest release, and only when it is chosen."""

from __future__ import annotations

import json
import re

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QMessageBox, QWidget

PROJECT = "lpts1011/Integral-Calculator"
LATEST = f"https://api.github.com/repos/{PROJECT}/releases/latest"
RELEASES = f"https://github.com/{PROJECT}/releases/latest"
TIME_LIMIT_MS = 15_000


def numbers(version: str) -> tuple[int, ...] | None:
    """(1, 10) for v1.10, so that it comes after 1.9."""
    found = re.fullmatch(r"v?(\d+(?:\.\d+)*)", version.strip())
    return tuple(map(int, found[1].split("."))) if found else None


def latest(answer: bytes) -> str | None:
    """The version that GitHub names, without the v."""
    try:
        tag = json.loads(answer)["tag_name"]
    except (ValueError, KeyError, TypeError):
        return None
    return tag.strip().removeprefix("v") if isinstance(tag, str) and numbers(tag) else None


class Updates(QObject):
    def __init__(self, window: QWidget, version: str):
        super().__init__(window)
        self.window, self.version = window, version
        self.network = QNetworkAccessManager(self)
        self.reply: QNetworkReply | None = None

    def check(self) -> None:
        if self.reply is not None:
            return
        request = QNetworkRequest(QUrl(LATEST))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"Integral-Studio")
        request.setTransferTimeout(TIME_LIMIT_MS)
        self.reply = self.network.get(request)
        self.reply.finished.connect(self._answered)

    def _answered(self) -> None:
        reply, self.reply = self.reply, None
        ok = reply.error() == QNetworkReply.NetworkError.NoError
        found = latest(bytes(reply.readAll())) if ok else None
        reply.deleteLater()
        self.tell(found)

    def tell(self, found: str | None) -> None:
        title = "Check for Updates"
        if found is None:
            QMessageBox.information(
                self.window, title, "GitHub could not be asked. Check the connection and try again."
            )
        elif numbers(found) <= numbers(self.version):
            QMessageBox.information(
                self.window, title, f"Integral Studio {self.version} is the latest version."
            )
        else:
            answer = QMessageBox.question(
                self.window,
                title,
                f"Integral Studio {found} is available. This is {self.version}.\n\n"
                "Open the download page?",
            )
            if answer == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(RELEASES))
