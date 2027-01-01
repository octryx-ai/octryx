"""The tool catalog for tool-set editing, grouped by connector and risk."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import Any

from ...tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from ...tool_contracts.connector_ownership import SERVICE_ONLY_TOOLS
from ...tool_contracts.metadata import get_tool_definition_metadata
from ..mcp_knowledge_descriptions import KNOWLEDGE_MCP_TOOL_NAMES, knowledge_mcp_descriptions
from .tool_sets import RISKS, entries_match, is_selector

ToolDefinitions = Callable[[], Mapping[str, dict[str, Any]]]

SELECTORS = (
    {"entry": "risk:read", "label": "Every read tool"},
    {"entry": "risk:write", "label": "Every write tool"},
    {"entry": "risk:admin", "label": "Every administration tool"},
    {"entry": "connector:*:write", "label": "Every connector write"},
)
PLATFORM = "Platform"


@lru_cache(maxsize=1)
def _catalog(definitions: ToolDefinitions) -> tuple[tuple[str, str, str, str], ...]:
    descriptions: dict[str, str] = {}
    for name, definition in definitions().items():
        if name in SERVICE_ONLY_TOOLS:
            continue
        function = definition.get("function") if isinstance(definition, dict) else None
        descriptions[name] = str((function or {}).get("description") or "")
    for name, description in knowledge_mcp_descriptions(descriptions).items():
        descriptions.setdefault(name, description)
    rows = []
    for name in sorted(descriptions):
        metadata = get_tool_definition_metadata(name)
        connector = str(metadata.connector or "") if metadata.owner_type == "connector" else ""
        risk = str(metadata.risk or "")
        rows.append((name, connector, risk if risk in RISKS else "write", descriptions[name].split("\n")[0][:300]))
    return tuple(rows)


def catalog_tool_names() -> list[str]:
    return sorted((BUILT_IN_TOOL_NAMES - SERVICE_ONLY_TOOLS) | KNOWLEDGE_MCP_TOOL_NAMES)


def tool_catalog(entries: list[str] | None = None, *, definitions: ToolDefinitions) -> dict[str, Any]:
    chosen = list(entries or [])
    rows = _catalog(definitions)
    groups: dict[str, dict[str, Any]] = {}
    for name, connector, risk, description in rows:
        group = groups.setdefault(connector, {"connector": connector or None,
                                              "label": connector.replace("_", " ").title() if connector else PLATFORM,
                                              "risks": {key: [] for key in RISKS}})
        group["risks"][risk].append({"name": name, "description": description,
                                     "in_set": entries_match(chosen, name) if chosen else False})
    names = {row[0] for row in rows}
    unknown = [entry for entry in chosen if not is_selector(entry) and entry not in names]
    ordered = sorted(groups.values(), key=lambda item: (item["connector"] is not None, item["label"]))
    return {"groups": ordered, "selectors": list(SELECTORS), "unknown_entries": unknown}


__all__ = ["SELECTORS", "catalog_tool_names", "tool_catalog"]
