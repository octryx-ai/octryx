"""The names and code descriptions of the tools the Knowledge MCP server registers by hand."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .connectors import CONNECTOR_BUILT_INS, CONNECTOR_DESCRIPTIONS, with_provider_phrases
from .knowledge import KNOWLEDGE_DESCRIPTIONS
from .notes import WORKSPACE_NOTE
from .work_items import (
    ANALYSIS_DESCRIPTIONS,
    COLLABORATION_DESCRIPTIONS,
    SESSION_DESCRIPTIONS,
    WORK_ITEM_DESCRIPTIONS,
)
from .workflow import WORKFLOW_DESCRIPTIONS

#: Tools whose text is written here; the registrations read it from this mapping.
MCP_DESCRIPTIONS: Mapping[str, str] = MappingProxyType({
    **with_provider_phrases({
        **SESSION_DESCRIPTIONS,
        **WORK_ITEM_DESCRIPTIONS,
        **COLLABORATION_DESCRIPTIONS,
        **ANALYSIS_DESCRIPTIONS,
        **KNOWLEDGE_DESCRIPTIONS,
        **WORKFLOW_DESCRIPTIONS,
    }),
    **CONNECTOR_DESCRIPTIONS,
})

#: Tools described by their built-in tool definition plus this suffix; the definition stays the text's owner.
BUILT_IN_DESCRIPTION_SUFFIXES: Mapping[str, str] = MappingProxyType({
    name: WORKSPACE_NOTE for name in (*CONNECTOR_BUILT_INS, "submit_spec_studio")
})

KNOWLEDGE_MCP_TOOL_NAMES = frozenset(MCP_DESCRIPTIONS) | frozenset(BUILT_IN_DESCRIPTION_SUFFIXES)


def knowledge_mcp_descriptions(built_in: Mapping[str, str]) -> dict[str, str]:
    """Every tool's code description; ``built_in`` maps built-in tool names to their definition's description."""
    return {**MCP_DESCRIPTIONS,
            **{name: built_in[name] + suffix for name, suffix in BUILT_IN_DESCRIPTION_SUFFIXES.items()}}


__all__ = [
    "BUILT_IN_DESCRIPTION_SUFFIXES",
    "KNOWLEDGE_MCP_TOOL_NAMES",
    "MCP_DESCRIPTIONS",
    "knowledge_mcp_descriptions",
]
