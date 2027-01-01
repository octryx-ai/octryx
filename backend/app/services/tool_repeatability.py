"""Whether one tool call may be repeated, from its stored metadata; what the metadata does not prove is ``unknown``."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..tool_contracts.capability_requirements import CAPABILITY_READ_ONLY
from ..tool_definitions import ToolDefinitionMetadata, get_tool_definition_metadata

READ, REPEATABLE, ONCE, UNKNOWN = "read", "repeatable", "once", "unknown"


async def _rest(db: AsyncSession, tool: str) -> str:
    from .rest_connector.common import retry_allowed, write_capability
    from .rest_connector.executor import find_operation
    from .rest_connector.tool_surface import refresh_rest_tool

    await refresh_rest_tool(db, tool)  # the gates and the emergency stop judge the same row
    found = await find_operation(db, tool)
    if found is None:
        return UNKNOWN
    if write_capability(found[1]) is None:
        return READ
    return REPEATABLE if retry_allowed(found[1]) else ONCE


async def _mcp(db: AsyncSession, workspace_id: str | None, server: str, tool: str) -> str:
    from .mcp_capability_gate import mcp_capability_decision

    capability = await mcp_capability_decision(db, workspace_id=workspace_id, server_name=server, tool_name=tool)
    if not capability.allowed:
        return UNKNOWN
    return {"read": READ, "write": ONCE, "admin": ONCE}.get(capability.risk, UNKNOWN)


def _refresh_plugins() -> None:
    from ..plugins.core.manager import refresh_plugin_tool_metadata

    try:
        refresh_plugin_tool_metadata()
    except (ImportError, AttributeError, RuntimeError, ValueError, OSError):
        return  # as at dispatch: a broken plugin leaves its tools without metadata, so they stay unknown


def _declared(metadata: ToolDefinitionMetadata) -> str:
    if "unknown" in (metadata.owner_type, metadata.risk) or metadata.owner_type == "runtime_bridge":
        return UNKNOWN
    if metadata.risk == "admin" and metadata.owner_type == "built_in":
        return ONCE if metadata.change_only else READ
    return READ if metadata.risk == "read" and not metadata.mutates_state else ONCE


async def call_repeatability(db: AsyncSession, tool: str, arguments: dict[str, Any], *, workspace_id: str | None,
                             capability_class: str) -> str:
    from .mcp_capability_gate import resolve_mcp_capability_ref

    if tool.startswith("rest__"):
        return await _rest(db, tool)
    ref = resolve_mcp_capability_ref(tool, arguments)
    if ref is not None:
        return await _mcp(db, workspace_id, ref.server_name, ref.tool_name)
    if tool.startswith("mcp__"):
        return UNKNOWN
    _refresh_plugins()
    metadata = get_tool_definition_metadata(tool)
    if metadata.execution_effect == "command":
        return READ if capability_class == CAPABILITY_READ_ONLY else ONCE
    if metadata.execution_effect == "fresh_checkout":
        return REPEATABLE
    return _declared(metadata) if metadata.execution_effect == "direct" else UNKNOWN


__all__ = ["ONCE", "READ", "REPEATABLE", "UNKNOWN", "call_repeatability"]
