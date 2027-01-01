"""One Workspace Jira configuration gives the same access decision on Source Sync, intake, tool, MCP and workflow."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models import BuiltInToolConfig, User, WorkItemSyncConfig
from app.services.knowledge.sources.sync.config_within import scope_within_connection
from app.services.knowledge.sources.sync.connections import resolve_connection
from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.jira import JiraConnector
from app.services.mcp_governed_caller import McpCaller
from app.services.mcp_governed_dispatch import EXTRA_GOVERNED_MCP_TOOLS, GOVERNED_MCP_TOOLS, run_governed_mcp_tool
from app.services.project.service import get_project_config
from app.services.secure_work.jira.jira_connector import fetch_jira_issues_for_sync
from app.services.secure_work.jira.jira_scope import guard_intake, issue_allowed, restrict_jql
from app.services.workflow_runs.sources.contract import (
    SourceContractError,
    SourceRequest,
    source_adapter,
    source_admits,
)
from app.tools.context import ToolContext
from app.tools.registry import execute_tool_with_plugins
from tests.egress_support import public_source_dns  # noqa: F401 - the fixture, used by name
from tests.jira_task_list_support import DcJira, dc_config, dc_issue, use_transport
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

TOOL = "search_jira_tickets"
ENTRIES = ("source_sync", "intake", "tool", "mcp", "workflow")
pytestmark = pytest.mark.usefixtures("public_source_dns")


@pytest.fixture
def jira(monkeypatch):
    # The server ignores the query: every entry must drop the foreign and the contradictory issue itself.
    issues = [dc_issue("BRD-1"), dc_issue("OPS-1"), dc_issue("BRD-2", project="OPS")]
    for number, issue in enumerate(issues, start=1):
        issue["id"] = str(number)
    server = DcJira(issues)
    use_transport(monkeypatch, server.transport())
    monkeypatch.setitem(GOVERNED_MCP_TOOLS, TOOL, EXTRA_GOVERNED_MCP_TOOLS[TOOL])
    return server


async def _workspace(db, allowed, *, active: bool = True) -> SimpleNamespace:
    workspace_id = await seed_workspace(db)
    member_id = await seed_member(db, workspace_id=workspace_id)
    db.add(BuiltInToolConfig(tool_name="jira", project_id=workspace_id, is_active=active,
                             config={**dc_config(None), "jira_allowed_projects": allowed}))
    await db.commit()
    return SimpleNamespace(id=workspace_id, member=member_id)


async def _source_sync(db, workspace, project: str, jira: DcJira) -> list[str] | None:
    try:
        connection = await resolve_connection(db, kind="jira", project_id=workspace.id)
    except ConnectorError:
        return None
    if not scope_within_connection("jira", {"project_keys": [project]}, connection):
        return None
    page = await JiraConnector(connection, project_keys=(project,), transport=jira.transport()).list_items(None, limit=10)
    return [item.title.split(":")[0] for item in page.items]


async def _intake(db, workspace, project: str, _jira: DcJira) -> list[str] | None:
    config = WorkItemSyncConfig(project_id=workspace.id, source_type="jira", connection_id="default",
                                filters_json={"project_keys": [project]})
    try:
        allowed = await guard_intake(db, config)
    except HTTPException:
        return None
    fetched = await fetch_jira_issues_for_sync(
        db, config=config, jql=restrict_jql(f"project = {project}", allowed), limit=10)
    if not fetched["configured"]:
        return None
    return [issue["key"] for issue in fetched["issues"] if issue_allowed(issue, allowed)]


def _tickets(answer: dict) -> list[str] | None:
    return [ticket["ticket_id"] for ticket in answer["results"]] if "results" in answer else None


async def _tool(db, workspace, project: str, _jira: DcJira) -> list[str] | None:
    context = ToolContext(user_id=workspace.member, project_ids=[workspace.id], roles=[], session_id=None, db=db,
                          project_config=await get_project_config(workspace.id, db))
    return _tickets(await execute_tool_with_plugins(TOOL, {"project_key": project}, context))


async def _mcp(db, workspace, project: str, _jira: DcJira) -> list[str] | None:
    caller = McpCaller(user_id=workspace.member, grant_id="grant-parity", scopes=("knowledge:read",),
                       workspace_header=workspace.id, client_name="claude-code")
    return _tickets(await run_governed_mcp_tool(db, caller=caller, tool_name=TOOL, arguments={"project_key": project}))


async def _workflow(db, workspace, project: str, _jira: DcJira) -> list[str] | None:
    settings = {"project_key": project}
    request = SourceRequest(workspace_id=workspace.id, query={"limit": 10}, settings=settings,
                            requester=await db.get(User, workspace.member))
    try:
        source_admits("jira", await get_project_config(workspace.id, db), settings)
        answer = await source_adapter("jira")(db, request)
    except SourceContractError:
        return None
    return [item["id"] for item in answer["items"]]


_READERS = dict(zip(ENTRIES, (_source_sync, _intake, _tool, _mcp, _workflow), strict=True))


@pytest.mark.parametrize("allowed", [["brd"], " brd, web "], ids=["list", "text"])
@pytest.mark.parametrize("entry", ENTRIES)
async def test_every_entry_reads_the_allowed_project_and_drops_foreign_issues(db, jira, entry, allowed):
    workspace = await _workspace(db, allowed)
    assert await _READERS[entry](db, workspace, "BRD", jira) == ["BRD-1"]
    assert jira.requests, "the read went through the connector"


@pytest.mark.parametrize("allowed", [["brd"], " brd, web "], ids=["list", "text"])
@pytest.mark.parametrize("entry", ENTRIES)
async def test_every_entry_refuses_another_project_before_jira_is_asked(db, jira, entry, allowed):
    workspace = await _workspace(db, allowed)
    assert await _READERS[entry](db, workspace, "OPS", jira) is None
    assert jira.requests == []


@pytest.mark.parametrize("entry", ENTRIES)
async def test_every_entry_refuses_a_deactivated_connector(db, jira, entry):
    workspace = await _workspace(db, ["BRD"], active=False)
    assert await _READERS[entry](db, workspace, "BRD", jira) is None
    assert jira.requests == []
