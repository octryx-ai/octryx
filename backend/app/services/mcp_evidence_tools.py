"""The names of the evidence tools an MCP client can call, the same as the chat's. Lists them; runs none."""

from __future__ import annotations

from app.connector_registry import providers

from .mcp_connector_tools import CONNECTOR_MCP_TOOLS
from .mcp_structured_graph_tools import STRUCTURED_GRAPH_MCP_TOOLS
from .mcp_web_tools import WEB_MCP_TOOLS

MCP_EVIDENCE_TOOLS = frozenset(
    {
        "knowledge_search",
        "knowledge_read",
        "knowledge_changes",
        "knowledge_code_impact",
        "knowledge_sources",
        *(spec.governed_read[0] for spec in providers().values() if spec.governed_read),
        "memory_recall",
        *CONNECTOR_MCP_TOOLS,
        *WEB_MCP_TOOLS,
        *STRUCTURED_GRAPH_MCP_TOOLS,
    }
)

__all__ = ["MCP_EVIDENCE_TOOLS"]
