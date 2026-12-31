"""Run every parity case on the desktop engine and write the cases and what it answers.

Usage: python web/parity_expected.py --out expected.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent
PYTHON = WEB.parent / "python"
# The engine as the browser has it.
sys.path[:0] = [str(PYTHON / "browser"), str(PYTHON), str(WEB / "tests")]

import calculation  # noqa: E402
from result_presenter import build_result_summary  # noqa: E402
from tests import fricas_host, giac_host  # noqa: E402
from web_parity_cases import CASES  # noqa: E402


def desktop_model(case: dict) -> dict:
    """The result summary the desktop tab builds for a case (see IntegralTab._work)."""
    context = calculation.read_context(
        case["function"], case.get("parameters", ""), case["lower"], case["upper"]
    )
    method = case.get("method") or calculation.AUTO_METHOD
    path = calculation.choose_path(method, context)
    if path == "numerical":
        result = calculation.run_numerical(method, context)
    else:
        result = calculation.auto_result(path, context, timeout=None)
    return build_result_summary(calculation.build_record(path, result, context))


def run_case(case: dict) -> dict:
    try:
        model = desktop_model(case)
    except Exception as exc:
        return {"error": str(exc)}
    return {"exact": model.get("exact"), "result": model.get("result")}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    # The site has Giac and FriCAS too, so the answers are compared with them.
    if not (giac_host.connect() and fricas_host.connect()):
        raise SystemExit("Node.js is needed for Giac and FriCAS")
    expected = {case["label"]: run_case(case) for case in CASES}
    data = {"cases": CASES, "expected": expected}
    Path(args.out).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
