"""Run every parity case on the desktop engine and write the cases and what it answers.

Usage: python web/parity_expected.py --out expected.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

import web_api  # noqa: E402
from web_parity_cases import CASES  # noqa: E402


def run_case(case: dict) -> dict:
    """The desktop flow: start, then exact when needed, else the chosen method."""
    request = {key: value for key, value in case.items() if key != "label"}
    started = web_api.start(request)
    if "error" in started:
        return {"error": started["error"]}
    if started["needs_exact"]:
        out = web_api.exact(started["context"], started["path"])
    else:
        out = web_api.numerical(started["context"], request["method"])
    if "model" not in out:
        return {"error": str(out)}
    model = out["model"]
    return {"exact": model.get("exact"), "result": model.get("result")}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    expected = {case["label"]: run_case(case) for case in CASES}
    data = {"cases": CASES, "expected": expected}
    Path(args.out).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
