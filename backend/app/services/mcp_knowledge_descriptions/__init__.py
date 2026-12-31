"""Tool names and code descriptions shared by MCP registration, prompt catalogs, work roles and devices."""

from __future__ import annotations

from .catalog import (
    BUILT_IN_DESCRIPTION_SUFFIXES,
    KNOWLEDGE_MCP_TOOL_NAMES,
    MCP_DESCRIPTIONS,
    knowledge_mcp_descriptions,
)
from .connectors import SEARCH_EXAMPLES
from .notes import WORKSPACE_NOTE
from .workflow import PHASE_OUTPUT_TEXTS

__all__ = [
    "BUILT_IN_DESCRIPTION_SUFFIXES",
    "KNOWLEDGE_MCP_TOOL_NAMES",
    "MCP_DESCRIPTIONS",
    "PHASE_OUTPUT_TEXTS",
    "SEARCH_EXAMPLES",
    "WORKSPACE_NOTE",
    "knowledge_mcp_descriptions",
]
