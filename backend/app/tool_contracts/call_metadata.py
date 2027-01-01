"""Governance metadata of one tool call: a read tool whose arguments make this call write is a write."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from .metadata import ToolDefinitionMetadata, get_tool_definition_metadata


def _auto_fix_writes(params: Mapping[str, Any]) -> bool:
    # Only an absent, null or literal false value is a check; any other value is judged as a write.
    value = params.get("auto_fix")
    return value is not None and value is not False


_WRITING_CALLS: dict[str, Callable[[Mapping[str, Any]], bool]] = {
    "lint_and_format_workspace": _auto_fix_writes,
}


def get_tool_call_metadata(tool_name: str, params: Mapping[str, Any] | None = None) -> ToolDefinitionMetadata:
    # Return the tool's metadata as it applies to a call with params; without params, by name alone.
    metadata = get_tool_definition_metadata(tool_name)
    writes = _WRITING_CALLS.get(str(tool_name or "").strip())
    if writes is None or not params or not writes(params):
        return metadata
    return replace(metadata, change_only=True, risk="write", approval_required=True, mutates_state=True,
                   filesystem_access="write", audit_required=True)


__all__ = ["get_tool_call_metadata"]
