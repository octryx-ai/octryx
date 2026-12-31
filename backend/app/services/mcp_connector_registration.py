"""Only publish complete, policy-checked MCP contributions."""
from octryx_connectors.provider import resolve

from app.connector_registry import providers

from .mcp_connector_tools import CONNECTOR_MCP_TOOLS
from .mcp_infra_registration import register_infrastructure
from .mcp_infra_tools import ACCESS_RULES


def register_connector_tools(server, call) -> None:
    for spec in sorted(providers().values(), key=lambda entry: entry.knowledge_order):
        if spec.key in ACCESS_RULES:
            continue
        if spec.registration and spec.mcp and set(spec.mcp) <= CONNECTOR_MCP_TOOLS.keys():
            resolve(spec.registration)(server, call)
    register_infrastructure(server, call, CONNECTOR_MCP_TOOLS)
