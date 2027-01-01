"""Custom REST operations for devices: two Knowledge MCP tools, ``rest_operations`` and ``rest_call``. Operations are
per-Workspace rows, so a device gets two static tools instead of one per operation."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.capability_requirements import (
    CAPABILITY_READ_ONLY,
    capability_covers,
    tool_required_capability,
)
from app.tool_contracts.context import ToolContext
from app.tool_contracts.metadata import get_tool_definition_metadata
from app.tool_contracts.session_rights import SessionToolRights

from ..db import async_session_factory
from ..models import User
from ..tools.knowledge_evidence import authorized_workspace
from .mcp_caller_workspace import failure
from .mcp_extra_scope import refusal
from .mcp_governed_caller import McpCaller
from .mcp_governed_knowledge import READ_SCOPE, WRITE_SCOPE, run_mcp_tool_chain
from .mcp_governed_knowledge_tools import AuthenticatedContext, mcp_caller
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_registry_tools import NOT_OFFERED, cap_to_class, session_rights, session_tool_context
from .mcp_result_content import mcp_result_checked

REST_WORKER = "mcp_rest_call"
UNKNOWN_OPERATION = refusal("not_found", "rest_operation_unknown",
                            "No REST operation of that name is available to you in this Workspace; "
                            "call rest_operations for the list.")


def _operation_class(rights: SessionToolRights, operation: str) -> str:
    # A phase names ``rest_call``, not the operation; a write is approved per call.
    writes = get_tool_definition_metadata(operation).risk == "write"
    return rights.call_class("rest_call", approved_per_call=writes)


async def _offered(context: ToolContext, rights: SessionToolRights) -> list[dict[str, Any]]:
    from .rest_connector.tool_surface import list_rest_tool_definitions
    from .tool_offer_policy import policy_visible_definitions

    needs = {definition["function"]["name"]: (definition, tool_required_capability(definition["function"]["name"]))
             for definition in await list_rest_tool_definitions(context.db, context, mcp=True)}
    allowed = [definition for name, (definition, required) in needs.items()
               if not rights.denies(name) and capability_covers(_operation_class(rights, name), required)]
    changing = frozenset(name for name, (_, required) in needs.items() if required != CAPABILITY_READ_ONLY)
    return policy_visible_definitions(allowed, context, locked_in_read_only=changing)


def _entry(definition: dict[str, Any]) -> dict[str, Any]:
    function = definition["function"]
    writes = get_tool_definition_metadata(function["name"]).risk == "write"
    return {"operation": function["name"], "description": function.get("description") or "",
            "class": "write" if writes else "read", "parameters": function.get("parameters") or {}}


async def rest_operations(context: ToolContext, arguments: dict[str, Any],
                          rights: SessionToolRights) -> dict[str, Any]:
    query = str(arguments.get("query") or "").strip().lower()
    entries = [_entry(definition) for definition in await _offered(context, rights)]
    if query:
        entries = [entry for entry in entries
                   if query in entry["operation"].lower() or query in entry["description"].lower()]
    return {"operations": entries, "count": len(entries)}


async def rest_call(context: ToolContext, arguments: dict[str, Any], scopes: tuple[str, ...],
                    rights: SessionToolRights) -> dict[str, Any]:
    from ..tools.registry import execute_tool_with_plugins

    name = str(arguments.get("operation") or "").strip()
    offered = {entry["operation"]: entry for entry in map(_entry, await _offered(context, rights))}
    if name not in offered:
        return dict(UNKNOWN_OPERATION)
    if offered[name]["class"] == "write" and WRITE_SCOPE not in scopes:
        return failure("scope_required")
    call_arguments = arguments.get("arguments")
    if call_arguments is not None and not isinstance(call_arguments, dict):
        return refusal("denied", "invalid_arguments", "arguments must be an object of the operation's parameters.")
    cap_to_class(context, _operation_class(rights, name), worker=REST_WORKER)
    return await execute_tool_with_plugins(name, dict(call_arguments or {}), context)


async def run_rest_mcp_tool(db: AsyncSession, *, caller: McpCaller, tool_name: str,
                            arguments: dict[str, Any]) -> dict[str, Any]:
    async def execute(user: User, workspace: str, session_id: str) -> dict[str, Any]:
        context = await session_tool_context(db, caller, user, workspace, session_id, worker=REST_WORKER)
        authorized = await authorized_workspace({}, context)
        if type(authorized) is dict:
            return authorized
        # The phase names these two tools; each operation behind them is judged by its own class.
        rights = await session_rights(db, caller, workspace)
        if not rights.in_phase(tool_name):
            return dict(NOT_OFFERED)
        if tool_name == "rest_operations":
            return await rest_operations(context, arguments, rights)
        result = await rest_call(context, arguments, caller.scopes, rights)
        return await mcp_result_checked(str(arguments.get("operation") or tool_name), result, workspace)

    return await run_mcp_tool_chain(db, caller=caller, tool_name=tool_name, arguments=arguments,
                                    required_scope=READ_SCOPE, execute=execute)


def register_rest_tools(server: FastMCP, authenticate: AuthenticatedContext) -> None:
    async def call(ctx: Context | None, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        caller = mcp_caller(ctx, authenticate)
        async with async_session_factory() as db:
            result = await run_rest_mcp_tool(db, caller=caller, tool_name=tool_name, arguments=arguments)
            await db.commit()
            return result

    @server.tool(description=MCP_DESCRIPTIONS["rest_operations"])
    async def rest_operations(query: str | None = None, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, "rest_operations", {"query": query})

    @server.tool(description=MCP_DESCRIPTIONS["rest_call"])
    async def rest_call(operation: str, arguments: dict[str, Any] | None = None,
                        ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, "rest_call", {"operation": operation, "arguments": arguments})


__all__ = ["REST_WORKER", "register_rest_tools", "rest_call", "rest_operations", "run_rest_mcp_tool"]
