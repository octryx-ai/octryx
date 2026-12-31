"""The marker line in a write's text fields: taken off before the write is compared, put back before it runs."""

from __future__ import annotations

from typing import Any

MARKER_PREFIX = "Written by an agent"


def without_markers(params: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    clean, lines = dict(params), {}
    for key, value in params.items():
        at = value.rfind(f"— {MARKER_PREFIX}") if isinstance(value, str) else -1
        if at >= 0:
            lines[key] = value[at:]
            clean[key] = value[:at].rstrip()
            if not clean[key]:  # the line alone: the agent sent no text of its own here
                del clean[key]
    return clean, lines


def with_markers(params: dict[str, Any], lines: dict[str, str]) -> dict[str, Any]:
    marked = dict(params)
    for key, line in lines.items():
        body = str(marked.get(key) or "").rstrip()
        marked[key] = f"{body}\n\n{line}" if body else line
    return marked


__all__ = ["MARKER_PREFIX", "with_markers", "without_markers"]
