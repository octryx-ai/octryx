"""Memory beyond the chat: the governed memory tools over the Knowledge MCP in the connection's Workspace,
automatic capture (off by default, verbatim only, never for a sub-agent) and the tool surfaces."""

from __future__ import annotations

import json

from sqlalchemy import select

from app.models import AuditLog, Session, ToolCall
from app.models.project.knowledge_memory import KnowledgeMemoryItem
from app.services.mcp_governed_caller import McpCaller
from app.services.mcp_governed_dispatch import run_governed_mcp_tool
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

READ_WRITE = ("knowledge:read", "knowledge:write")


def _caller(user_id: str, **overrides) -> McpCaller:
    values = {
        "user_id": user_id,
        "grant_id": f"grant-{user_id[:8]}",
        "scopes": READ_WRITE,
        "client_name": "claude-code",
    }
    values.update(overrides)
    return McpCaller(**values)


async def _mcp(db, caller: McpCaller, tool_name: str, **arguments):
    return await run_governed_mcp_tool(db, caller=caller, tool_name=tool_name, arguments=arguments)


async def test_mcp_memory_is_scoped_by_the_connection_and_personal_memory_stays_personal(db):
    workspace_id = await seed_workspace(db)
    other_id = await seed_workspace(db)
    owner_id = await seed_member(db, workspace_id=workspace_id, role="member")
    colleague_id = await seed_member(db, workspace_id=workspace_id, role="member")
    owner = _caller(owner_id, workspace_header=workspace_id, request_ref="req-7")

    # A model-supplied project_id is not an input: the item lands in the connection's Workspace.
    recorded = await _mcp(db, owner, "memory_remember", text="I prefer short answers.", project_id=other_id)
    assert (recorded["state"], recorded["author_class"], recorded["memory_state"]) == (
        "recorded",
        "human_stated",
        "observed",
    )
    row = await db.get(KnowledgeMemoryItem, recorded["memory_id"])
    assert (row.project_id, row.owner_user_id, row.turn_ref) == (workspace_id, owner_id, "req-7")
    # Provenance is the grant's MCP auto session.
    session = await db.get(Session, row.session_id)
    assert (session.agent_type, session.user_id) == ("external_agent", owner_id)

    recalled = await _mcp(db, owner, "memory_recall", query="short answers")
    assert (recalled["state"], recalled["kind"], recalled["not_source_evidence"]) == ("ok", "memory", True)
    colleague = _caller(colleague_id, workspace_header=workspace_id)
    assert (await _mcp(db, colleague, "memory_recall", query="short answers"))["state"] == "no_match"

    # The Workspace must come from the connection; outside the grant or membership it is unknown.
    assert (await _mcp(db, _caller(owner_id), "memory_recall"))["state"] == "needs_configuration"
    bound = _caller(owner_id, bound_project_ids=(workspace_id,))
    assert (await _mcp(db, bound, "memory_recall", purpose="list"))["state"] == "ok"
    assert (await _mcp(db, bound, "memory_recall"))["items"] == []
    assert (await _mcp(db, _caller(owner_id, workspace_header=other_id), "memory_recall"))["state"] == "not_found"
    bound_elsewhere = _caller(owner_id, bound_project_ids=(other_id,), workspace_header=workspace_id)
    assert (await _mcp(db, bound_elsewhere, "memory_recall"))["state"] == "not_found"
    read_only = _caller(owner_id, workspace_header=workspace_id, scopes=("knowledge:read",))
    assert (await _mcp(db, read_only, "memory_remember", text="Remember this."))["state"] == "denied"
    # The fixed refusals of the chat tool hold over MCP too.
    secret = await _mcp(db, owner, "memory_remember", text="Remember password=Hunter2Hunter2 please.")
    assert (secret["state"], secret["reason"]) == ("denied", "secret_detected")

    # Neither the activity rows nor the audit log keep a copy of the memory text.
    activity = (await db.execute(select(ToolCall.parameters).where(ToolCall.session_id == row.session_id))).scalars()
    audits = (await db.execute(select(AuditLog.details).where(AuditLog.user_id == owner_id))).scalars()
    stored = json.dumps([*activity, *audits])
    assert "short answers" not in stored and "Hunter2" not in stored


async def test_the_mcp_server_offers_the_governed_tools_without_a_workspace_argument():
    from mcp.server.fastmcp import FastMCP

    from app.services.mcp_governed_knowledge_tools import register_governed_knowledge_tools
    from app.services.mcp_knowledge_ledger_tools import register_knowledge_ledger_tools

    server = FastMCP("test")
    register_governed_knowledge_tools(server, lambda ctx: ("u", None, None, ()), run_tool=run_governed_mcp_tool)
    register_knowledge_ledger_tools(server, lambda ctx: ("u", None, None, ()))
    tools = {tool.name: tool for tool in await server.list_tools()}
    # knowledge_search, knowledge_read, knowledge_changes and the memory tools are registry tools (``surfaces``).
    assert set(tools) == {"knowledge_code_impact", "episode_summary", "jira_release_status"}
    for tool in tools.values():
        assert not {"project_id", "workspace_id", "user_id"} & set(tool.inputSchema["properties"])


