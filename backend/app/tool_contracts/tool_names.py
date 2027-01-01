"""Single source of truth for all tool name constants."""

from __future__ import annotations

from enum import StrEnum

from . import provider_modules
from .tool_groups import ENTRIES


def _groups() -> dict[str, list[tuple[int, str]]]:
    groups: dict[str, list[tuple[int, str]]] = {}
    for entries in (ENTRIES, *(m.ENTRIES for m in provider_modules("tool_groups", point="tools.groups").values())):
        for group, position, name in entries:
            groups.setdefault(group, []).append((position, name))
    return groups


_GROUPS = _groups()
ToolName = StrEnum("ToolName", {name.upper(): name for _, name in sorted(_GROUPS["names"])})


def _members(group: str) -> tuple[ToolName, ...]:
    return tuple(ToolName(name) for _, name in sorted(_GROUPS.get(group, ())))


CODING_CORE_TOOL_NAMES = _members("CODING_CORE_TOOL_NAMES")
CODING_PREFLIGHT_TOOL_NAMES = frozenset(_members("CODING_PREFLIGHT_TOOL_NAMES"))
GENERAL_CORE_TOOL_NAMES = _members("GENERAL_CORE_TOOL_NAMES")
READONLY_TOOL_NAMES = frozenset(_members("READONLY_TOOL_NAMES"))
TURN_META_TOOL_NAMES = frozenset(_members("TURN_META_TOOL_NAMES"))

__all__ = [
    "CODING_CORE_TOOL_NAMES",
    "CODING_PREFLIGHT_TOOL_NAMES",
    "GENERAL_CORE_TOOL_NAMES",
    "READONLY_TOOL_NAMES",
    "TURN_META_TOOL_NAMES",
    "ToolName",
]
