"""The governed tools of the Knowledge MCP and their runner: the chat's tool classes in the shared chain
(``mcp_governed_knowledge``). Only the MCP server and the HTTP route import this module."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connector_registry import providers, resolve
from app.tool_contracts.context import ToolContext

from ..models import Project, User
from ..tools.knowledge_evidence.changes import KnowledgeChangesTool
from ..tools.knowledge_evidence.read import KnowledgeReadTool
from ..tools.knowledge_evidence.search import KnowledgeSearchTool
from ..tools.knowledge_memory.recall import MemoryRecallTool
from ..tools.knowledge_memory.remember import MemoryRememberTool
from .devices.device_turn_results import keep_turn_diagram, made_diagram
from .mcp_artifact_tools import ARTIFACT_MCP_TOOLS
from .mcp_caller_workspace import failure
from .mcp_calling_session import calling_session
from .mcp_code_impact import McpKnowledgeCodeImpactTool
from .mcp_connector_tools import CONNECTOR_MCP_TOOLS
from .mcp_governed_caller import McpCaller
from .mcp_governed_knowledge import READ_SCOPE, WRITE_SCOPE, mcp_handler_clock, run_mcp_tool_chain
from .mcp_result_content import mcp_result_checked
from .mcp_structured_graph_tools import STRUCTURED_GRAPH_MCP_TOOLS
from .mcp_web_tools import WEB_MCP_TOOLS
from .run_capability.direct_dispatch import execute_with_capability_check
from .run_capability.worker_profiles import worker_tool_context_state
from .tool_access_policy import tool_project_policy_decision

# Connector reads, diagrams and governed web search/fetch: the chat's classes behind the chat's gates.
EXTRA_GOVERNED_MCP_TOOLS: dict[str, tuple[Any, str]] = {
    name: (tool, READ_SCOPE)
    for name, tool in {
        **CONNECTOR_MCP_TOOLS, **ARTIFACT_MCP_TOOLS, **WEB_MCP_TOOLS, **STRUCTURED_GRAPH_MCP_TOOLS
    }.items()
}
GOVERNED_MCP_TOOLS: dict[str, tuple[Any, str]] = {
    # The platform's one Knowledge search: the same class, schema and name as in the chat.
    "knowledge_search": (KnowledgeSearchTool(), READ_SCOPE),
    "knowledge_read": (KnowledgeReadTool(), READ_SCOPE),
    "knowledge_changes": (KnowledgeChangesTool(), READ_SCOPE),
    **{p.governed_read[0]: (resolve(p.governed_read[1])(), READ_SCOPE)
       for p in providers().values() if p.governed_read},
    "memory_recall": (MemoryRecallTool(), READ_SCOPE),
    "memory_remember": (MemoryRememberTool(), WRITE_SCOPE),
    **EXTRA_GOVERNED_MCP_TOOLS,
}


def _code_impact_tool(caller: McpCaller) -> Any:
    return McpKnowledgeCodeImpactTool(session_key=caller.session_key)


# Tools that need the connection's transport settings (the session key) are built per call.
CALLER_BOUND_MCP_TOOLS: dict[str, tuple[Callable[[McpCaller], Any], str]] = {
    "knowledge_code_impact": (_code_impact_tool, READ_SCOPE),
}


async def _project_policy_allows(db: AsyncSession, workspace_id: str, tool_name: str) -> bool:
    config = (await db.execute(select(Project.config).where(Project.id == workspace_id))).scalar_one_or_none()
    return tool_project_policy_decision(tool_name, config if isinstance(config, dict) else {}).allowed


async def run_governed_mcp_tool(
    db: AsyncSession, *, caller: McpCaller, tool_name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    if tool_name in CALLER_BOUND_MCP_TOOLS:
        factory, required_scope = CALLER_BOUND_MCP_TOOLS[tool_name]
        tool = factory(caller)
    else:
        tool, required_scope = GOVERNED_MCP_TOOLS[tool_name]
    clock = mcp_handler_clock(tool_name)

    async def execute(user: User, workspace: str, session_id: str) -> dict[str, Any]:
        if not await _project_policy_allows(db, workspace, tool_name):
            # The chat's project tool policy, on the Workspace row (the MCP call has no turn config).
            return failure("tool_policy_denied")
        context = ToolContext(
            user_id=str(user.id),
            project_ids=[workspace],
            roles=[],
            session_id=session_id,
            project_config={"project_id": workspace},
            db=db,
            request_id=caller.request_ref,
            run_capability=worker_tool_context_state("mcp_governed_knowledge"),
            handler_clock=clock,
        )
        result = await execute_with_capability_check(tool, dict(arguments), context)
        if made_diagram(tool_name, result):
            gateway = await calling_session(db, caller, user, workspace) if workspace else None
            await keep_turn_diagram(db, gateway=gateway, user=user, workspace=workspace, tool_name=tool_name,
                                    result=result)
        return await mcp_result_checked(tool_name, result, workspace)  # content check

    return await run_mcp_tool_chain(db, caller=caller, tool_name=tool_name, arguments=arguments,
                                    required_scope=required_scope, execute=execute, clock=clock)


__all__ = ["CALLER_BOUND_MCP_TOOLS", "EXTRA_GOVERNED_MCP_TOOLS", "GOVERNED_MCP_TOOLS", "run_governed_mcp_tool"]
