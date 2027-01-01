"""The tool calls of one turn: reading their results, and planning the next call."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable
from typing import Any


class TurnToolHistory:
    def __init__(self, entries: Iterable[Any] | None) -> None:
        self._entries = [entry for entry in entries or () if isinstance(entry, dict)]

    def __len__(self) -> int:
        return len(self._entries)

    def attempted(self, tool_names: set[str]) -> bool:
        names = {str(name or "").strip() for name in tool_names} - {""}
        return any(_tool_name(entry) in names for entry in self._entries)

    def successful_results(self, tool_name: str) -> list[dict[str, Any]]:
        results = [entry.get("result") for entry in self._entries if _tool_name(entry) == tool_name]
        return [_compact_result(result) for result in results if isinstance(result, dict) and not result.get("error")]

    def latest_successful_result(self, tool_name: str) -> dict[str, Any]:
        results = self.successful_results(tool_name)
        return dict(results[-1]) if results else {}


def planned_tool_calls(
    tool_name: str, arguments: dict[str, Any], allowed_tool_names: set[str] | None
) -> list[dict[str, Any]]:
    allowed = {str(item).strip() for item in (allowed_tool_names or set()) if str(item).strip()}
    if allowed and tool_name not in allowed:
        return []
    return [
        {
            "id": f"workflow-{uuid.uuid4()}",
            "type": "function",
            "function": {
                "name": tool_name,
                "arguments": json.dumps(arguments, ensure_ascii=False),
            },
        }
    ]


def _tool_name(entry: dict[str, Any]) -> str:
    return str(entry.get("tool_name") or "").strip()


def _compact_result(result: dict[str, Any]) -> dict[str, Any]:
    preview = result.get("preview")
    if isinstance(preview, dict):
        compact = preview.get("compact_result")
        if isinstance(compact, dict):
            return compact
    return result


__all__ = ["TurnToolHistory", "planned_tool_calls"]
