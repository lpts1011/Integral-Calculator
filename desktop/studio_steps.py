"""The steps of a result as text."""

from __future__ import annotations

from typing import Any


def as_text(heading: str, data: dict[str, Any]) -> str:
    """The chosen method as text: explanations in words, formulas in LaTeX."""
    model, labels = data.get("model", {}), data.get("labels", {})
    methods = model.get("methods") or []
    method = methods[min(model.get("method_index") or 0, len(methods) - 1)] if methods else {}
    parts = [part for part in (heading, method.get("label")) if part]
    for number, step in enumerate(method.get("steps") or model.get("steps") or [], 1):
        lines = [
            f"{number}. {labels.get(step.get('key'), step.get('key', ''))}",
            step.get("latex") or labels.get(step.get("text_key")) or step.get("text"),
            step.get("why"),
            labels.get(step.get("detail_key")) or step.get("detail"),
        ]
        parts.append("\n".join(line for line in lines if line))
    return "\n\n".join(parts)
