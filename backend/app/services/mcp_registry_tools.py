"""The registry's tools on the session MCP endpoint: the chat's visible set (``tool_offer_policy``), called through the
registry's governed dispatch inside the MCP chain; a write or admin call waits for approval (worker ``mcp_session``)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from mcp.types import Tool as MCPTool
from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.capability_requirements import CAPABILITY_READ_ONLY, tool_required_capability
from app.tool_contracts.context import ToolContext
from app.tool_contracts.mcp_grant_scopes import PLATFORM_TOOL_SCOPES, RUN_TOOL_SCOPES, is_run_tool
from app.tool_contracts.metadata import get_tool_definition_metadata
from app.tool_contracts.session_rights import REGISTRY_TWINS, SessionToolRights, session_tool_class
from app.tool_contracts.session_run_tools import SessionRunTools
from app.tool_definitions.served_catalog import AGENT_TYPE, served_definitions
from app.tool_definitions.served_catalog import definition_name as _name

from ..models import User
from .mcp_auto_session import record_mcp_tool_activity
from .mcp_caller_workspace import failure
from .mcp_calling_session import calling_session
from .mcp_extra_scope import chat_tool_project_config, refusal, user_platform_roles
from .mcp_governed_caller import McpCaller
from .mcp_governed_knowledge import READ_SCOPE, WRITE_SCOPE, mcp_handler_clock, run_mcp_tool_chain
from .mcp_knowledge_observability import enforce_mcp_knowledge_rate_limit
from .run_capability.classes import RUN_CAPABILITY_CLASS_KEY
from .run_capability.worker_profiles import worker_tool_context_state
from .tool_access_policy_config import project_enforces_read_only_tools
from .tool_offer_policy import policy_visible_definitions

MCP_SESSION_WORKER = "mcp_session"
#: Tools on the person's own data that also run without a connection Workspace (the platform default policy applies):
#: ``knowledge_projects`` is how a client finds the Workspace to bind.
PERSON_SCOPED_TOOLS = frozenset({"knowledge_projects", "task_list", "task_runs", "approval_list", "policy_effective",
                                 "entity_search", "entity_neighbors"})
NOT_OFFERED = refusal("not_found", "tool_not_offered",
                      "No tool of that name is offered to you in this session; use tool_search to find one.")


async def session_tool_context(db: AsyncSession, caller: McpCaller, user: User, workspace: str, session_id: str, *,
                               worker: str = MCP_SESSION_WORKER) -> ToolContext:
    from .work_role_model.surfaces import mcp_grant

    if workspace:
        config = await chat_tool_project_config(db, user_id=str(user.id), workspace_id=workspace)
    else:
        config = {"user_roles": await user_platform_roles(db, str(user.id))}
    context = ToolContext(
        user_id=str(user.id),
        project_ids=[workspace] if workspace else [],
        roles=list(config.get("user_roles") or []),  # the chat's platform roles (``viewer`` when none)
        session_id=session_id,
        project_config=config,
        db=db,
        request_id=caller.request_ref,
        capability_type=AGENT_TYPE,
        run_capability=worker_tool_context_state(worker),
    )
    context.work_role_grant = await mcp_grant(db, str(user.id), workspace) if workspace else None
    context.mcp_caller = caller
    return context


def cap_to_class(context: ToolContext, run_class: str, *, worker: str = MCP_SESSION_WORKER) -> None:
    # Dispatch judges the call's arguments against what the session may do, never against the worker's own class.
    session = SimpleNamespace(run_capability={RUN_CAPABILITY_CLASS_KEY: run_class})
    context.run_capability = worker_tool_context_state(worker, parent_context=session)


def offered_definitions(context: ToolContext, skip: frozenset[str] = frozenset(), *,
                        rights: SessionToolRights) -> list[dict[str, Any]]:
    from .run_capability.chat_writes import is_chat_connector_write_tool

    allowed = [definition for definition in served_definitions(skip, change_tools=rights.change_tools)
               if rights.allows(_name(definition), approved_per_call=is_chat_connector_write_tool(_name(definition)))]
    changing = frozenset(name for name in map(_name, allowed) if tool_required_capability(name) != CAPABILITY_READ_ONLY)
    # A high-risk connector write the Workspace has not explicitly allowed is offered as in a chat: there the person
    # confirms each call, here a person approves each call in Octryx.
    return policy_visible_definitions(allowed, context, confirmed_per_call=is_chat_connector_write_tool,
                                      locked_in_read_only=changing)


def mcp_tool(definition: dict[str, Any]) -> MCPTool:
    function = definition.get("function") or {}
    return MCPTool(name=str(function.get("name") or ""), description=str(function.get("description") or ""),
                   inputSchema=dict(function.get("parameters") or {"type": "object", "properties": {}}))


def required_scope(tool_name: str) -> str:
    # A tool with its own grant scope keeps it; every other read or write needs the Knowledge read or write scope.
    if tool_name in RUN_TOOL_SCOPES:
        return RUN_TOOL_SCOPES[tool_name]
    if tool_name in PLATFORM_TOOL_SCOPES:
        return PLATFORM_TOOL_SCOPES[tool_name]
    return WRITE_SCOPE if get_tool_definition_metadata(tool_name).risk in {"write", "admin"} else READ_SCOPE


async def member_workspace(db: AsyncSession, user_id: str, workspace: str) -> bool:
    from .access_control import get_project_role_for_user

    return not workspace or bool(await get_project_role_for_user(db, user_id, workspace))


async def session_rights(db: AsyncSession, caller: McpCaller, workspace: str) -> SessionToolRights:
    from .gateway_actions.session_change import session_tool_rights

    user = await db.get(User, caller.user_id)
    if user is None or not user.is_active or not await member_workspace(db, str(user.id), workspace):
        return SessionToolRights()
    gateway = await calling_session(db, caller, user, workspace) if workspace else None
    return await session_tool_rights(db, gateway, user, workspace,
                                     names_session=bool(caller.session_key or caller.chat_session_id))


async def offered_hand_written(db: AsyncSession, caller: McpCaller, workspace: str, names: list[str], *,
                               rights: SessionToolRights) -> frozenset[str]:
    # Tools the server registers by hand. Without a session, the person's role and the grant's scope decide a write.
    offered = frozenset(name for name in names if rights.in_phase(name)
                        and (is_run_tool(name) or rights.allows(name, approved_per_call=True)))
    writes = {name for name in offered if not is_run_tool(name) and session_tool_class(name) != CAPABILITY_READ_ONLY}
    user = await db.get(User, caller.user_id) if writes and workspace else None
    if user is None:
        return offered
    context = await session_tool_context(db, caller, user, workspace, "")
    if project_enforces_read_only_tools(context.project_config):
        return offered - writes
    twins = {REGISTRY_TWINS[name]: name for name in writes if name in REGISTRY_TWINS}
    definitions = [{"type": "function", "function": {"name": twin}} for twin in twins]
    visible = set(map(_name, policy_visible_definitions(definitions, context)))
    return offered - {name for twin, name in twins.items() if twin not in visible}


async def hand_written_refusal(db: AsyncSession, caller: McpCaller, workspace: str, tool_name: str,
                               arguments: dict[str, Any]) -> dict[str, Any] | None:
    # A direct call of a hand-written tool: refused where the listing hides it, held where its registry twin is.
    if is_run_tool(tool_name):
        return None
    rights = await session_rights(db, caller, workspace)
    if tool_name not in await offered_hand_written(db, caller, workspace, [tool_name], rights=rights):
        return dict(NOT_OFFERED)
    if tool_name not in REGISTRY_TWINS or WRITE_SCOPE not in caller.scopes:
        return None  # without the scope the tool itself refuses, and nobody is asked
    return await _twin_refusal(db, caller, workspace, tool_name, arguments, rights)


async def _twin_refusal(db: AsyncSession, caller: McpCaller, workspace: str, tool_name: str,
                        arguments: dict[str, Any], rights: SessionToolRights) -> dict[str, Any] | None:
    from ..tools.registry_governance import run_governed_tool_checks

    user = await db.get(User, caller.user_id)
    await enforce_mcp_knowledge_rate_limit(api_key_id=caller.grant_id, user_id=caller.user_id, tool_name=tool_name)
    activity = await record_mcp_tool_activity(db, user=user, grant_id=caller.grant_id, client_name=caller.client_name,
                                              tool_name=tool_name, arguments=_argument_names(arguments))
    context = await _approval_context(db, caller, user, workspace, activity)
    cap_to_class(context, rights.call_class(tool_name, approved_per_call=True))
    refused = await run_governed_tool_checks(REGISTRY_TWINS[tool_name], dict(arguments), context)
    return None if refused is None else {**refused, "tool_name": tool_name}


async def _approval_context(db: AsyncSession, caller: McpCaller, user: User, workspace: str,
                            activity: str) -> ToolContext:
    from .devices.device_turn_results import caller_device_job

    # The person's session the call belongs to, which holds its approvals across turns: the platform session of
    # the device or runner job the launcher session runs (each turn has a launcher session of its own), else that
    # launcher session, else the connection's daily activity session.
    gateway = await calling_session(db, caller, user, workspace) if workspace else None
    job = await caller_device_job(db, gateway, user, workspace)
    session_id = str(job.session_id) if job is not None else str(gateway.id) if gateway is not None else activity
    context = await session_tool_context(db, caller, user, workspace, session_id)
    context.turn_permission_mode = str(getattr(job, "turn_permission_mode", "") or "")  # the job's, never input
    return context


async def offered_tools(db: AsyncSession, caller: McpCaller, workspace: str, skip: frozenset[str], *,
                        rights: SessionToolRights | None = None) -> list[MCPTool]:
    # ``workspace`` empty: the connection names none, and only the person-scoped tools are offered.
    user = await db.get(User, caller.user_id)
    if user is None or not user.is_active or not await member_workspace(db, str(user.id), workspace):
        return []
    context = await session_tool_context(db, caller, user, workspace, "")
    rights = rights or await session_rights(db, caller, workspace)
    return [mcp_tool(definition) for definition in offered_definitions(context, skip, rights=rights)
            if workspace or _name(definition) in PERSON_SCOPED_TOOLS]


async def call_registry_tool(db: AsyncSession, *, caller: McpCaller, tool_name: str, arguments: dict[str, Any],
                             skip: frozenset[str], run_tools: SessionRunTools | None) -> dict[str, Any]:
    from ..tools.registry import execute_tool_with_plugins
    from .run_capability.chat_writes import is_chat_connector_write_tool

    clock = mcp_handler_clock(tool_name)

    async def execute(user: User, workspace: str, session_id: str) -> dict[str, Any]:
        if not await member_workspace(db, str(user.id), workspace):
            return failure("not_found")  # outside the person's Workspaces is indistinguishable from unknown
        context = await _approval_context(db, caller, user, workspace, session_id)
        context.run_tools = run_tools
        context.handler_clock = clock
        # Never trusts an earlier listing or tool_search: the visible set is decided again for every call.
        rights = await session_rights(db, caller, workspace)
        offered = {_name(definition) for definition in offered_definitions(context, skip, rights=rights)}
        if tool_name not in offered or not (workspace or tool_name in PERSON_SCOPED_TOOLS):
            return dict(NOT_OFFERED)
        cap_to_class(context, rights.call_class(tool_name, approved_per_call=is_chat_connector_write_tool(tool_name)))
        return await execute_tool_with_plugins(tool_name, dict(arguments), context)

    scope = required_scope(tool_name)
    result = await run_mcp_tool_chain(db, caller=caller, tool_name=tool_name, arguments=_argument_names(arguments),
                                      required_scope=scope, execute=execute,
                                      workspace_optional=tool_name in PERSON_SCOPED_TOOLS, clock=clock)
    return {**result, "required_scope": scope} if scope not in caller.scopes else result


def _argument_names(arguments: dict[str, Any]) -> dict[str, Any]:
    # The activity row keeps the argument names only; the tool gets the values through ``execute``.
    return {"argument_names": sorted(str(key) for key in arguments)}


__all__ = [
    "MCP_SESSION_WORKER",
    "NOT_OFFERED",
    "PERSON_SCOPED_TOOLS",
    "call_registry_tool",
    "cap_to_class",
    "hand_written_refusal",
    "member_workspace",
    "mcp_tool",
    "offered_definitions",
    "offered_hand_written",
    "offered_tools",
    "required_scope",
    "served_definitions",
    "session_rights",
    "session_tool_context",
]
