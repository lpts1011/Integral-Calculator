"""Take an integral apart as the editor writes it: ``int  _0^1x^2 d x``."""

from __future__ import annotations

import re

_LETTER = r"[A-Za-z]+(?:_\w|_\(\w+\))?"
_END = re.compile(rf"^(.*)\bd\s+({_LETTER})\s*$", re.S)
_DIFFERENTIAL = re.compile(rf"\bd\s+{_LETTER}")


class IntegralError(ValueError):
    """What is wrong with the integral, in words for the reader."""


def _group(text: str) -> tuple[str, str]:
    """A bracket or one character from the start of the text, and the rest."""
    if not text.startswith("("):
        return text[:1], text[1:]
    depth = 0
    for i, character in enumerate(text):
        depth += (character == "(") - (character == ")")
        if depth == 0:
            return text[1:i], text[i + 1 :]
    return text[1:], ""


def _blank(text: str) -> bool:
    return not text.strip("() ")


def split_integral(text: str) -> tuple[str, str, str, str]:
    """``(lower, upper, function, variable)``; blank limits are empty."""
    rest = re.sub(r"^\s*int\b\s*", "", text)
    limits = {"_": "", "^": ""}
    while rest[:1] in limits:
        mark = rest[0]
        limits[mark], rest = _group(rest[1:])
        rest = rest.lstrip()
    lower, upper = ("" if _blank(limits[mark]) else limits[mark].strip() for mark in "_^")
    if re.search(r"\bint\b", rest):
        raise IntegralError("Double integrals cannot be read yet.")
    end = _END.match(rest)
    if end is None:
        if _DIFFERENTIAL.search(re.sub(r"\([^()]*\)", "", rest)):
            raise IntegralError("Nothing can follow dx. Give the integral a line of its own.")
        raise IntegralError("End the integral with dx.")
    if bool(lower) != bool(upper):
        raise IntegralError("Fill in both limits, or leave both blank.")
    return lower, upper, end[1].strip(), end[2]
