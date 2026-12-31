"""``code_graph_summary`` traces one Work Item only for a grant, a Workspace and repositories the caller may read."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from mcp.server.fastmcp import FastMCP
from sqlalchemy import select

from app.models import AuditLog
from app.services import mcp_code_graph_tools as tools
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_outsider
from tests.mcp_claude_code_parity_support import _native
from tests.mcp_native_support import mcp_request, native_token
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

pytestmark = pytest.mark.asyncio

TOOL, KEY = "code_graph_summary", "APP-21"
WORK_SCOPES = ("knowledge:read", "work:manage")


@pytest.fixture
def traced(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    async def get_delivery_trace(_db, user, **arguments):
        calls.append({"user": user.id, **arguments})
        return {"status": "direct_evidence", "work_item_key": arguments["work_item_key"]}

    monkeypatch.setitem(sys.modules, "app.services.code_intelligence.delivery_trace",
                        SimpleNamespace(get_delivery_trace=get_delivery_trace))
    return calls


async def _seed(db) -> SimpleNamespace:
    workspace = await add_workspace(db)
    user = await fetch_user(db, await seed_member(db, workspace_id=workspace, role="viewer"))
    repos = [(await add_repository(db, workspace, name)).id for name in ("web", "api")]
    return SimpleNamespace(workspace=workspace, user=user, repos=repos)


def _arguments(world, **changes) -> dict:
    return {"project_id": world.workspace, "work_item_key": KEY, "repository_ids": world.repos,
            "_grant_projects": None, "_grant_scopes": WORK_SCOPES, **changes}


async def _refused(db, user, arguments) -> int:
    with pytest.raises(HTTPException) as refused:
        await tools.mcp_code_graph_summary(db, user=user, arguments=arguments)
    return refused.value.status_code


async def test_the_trace_gets_the_workspace_and_the_named_repositories(db, traced):
    world = await _seed(db)
    for bound in (None, [world.workspace]):
        result = await tools.mcp_code_graph_summary(
            db, user=world.user, arguments=_arguments(world, _grant_projects=bound))
        assert result == {"status": "direct_evidence", "work_item_key": KEY}
    assert traced == [{"user": world.user.id, "workspace_id": world.workspace, "repository_ids": world.repos,
                       "work_item_key": KEY}] * 2


@pytest.mark.parametrize("changes", [
    {"project_id": ""},
    {"repository": "web"},
    {"work_item_key": ""},
    {"work_item_key": "  "},
    {"work_item_key": "A\x00"},
    {"work_item_key": "A" * 221},
    {"repository_ids": None},
    {"repository_ids": []},
    {"repository_ids": "one"},
    {"repository_ids": [""]},
    {"repository_ids": [7]},
    {"repository_ids": ["one", "one"]},
    {"repository_ids": [f"repo-{number}" for number in range(11)]},
], ids=lambda changes: "-".join(changes))
async def test_an_incomplete_or_mixed_selection_is_refused(db, traced, changes):
    world = await _seed(db)
    assert await _refused(db, world.user, _arguments(world, **changes)) == 400
    assert traced == []


@pytest.mark.parametrize("scopes", [None, (), ("knowledge:read",), ("knowledge:read", "workflow:read")])
async def test_a_grant_without_the_work_scope_is_refused(db, traced, scopes):
    world = await _seed(db)
    assert await _refused(db, world.user, _arguments(world, _grant_scopes=scopes)) == 403
    assert traced == []


async def test_a_workspace_outside_the_membership_or_the_grant_is_not_found(db, traced):
    world = await _seed(db)
    other = await add_workspace(db)
    outsider = await fetch_user(db, await seed_outsider(db))
    assert await _refused(db, outsider, _arguments(world)) == 404
    for bound in ([], [other]):
        assert await _refused(db, world.user, _arguments(world, _grant_projects=bound)) == 404
    assert await _refused(db, world.user, _arguments(world, project_id=other)) == 404
    assert traced == []


@pytest.mark.parametrize("case", ["unknown", "foreign", "inactive", "closed"])
async def test_one_unavailable_repository_refuses_the_whole_trace(db, traced, case):
    world = await _seed(db)
    if case == "unknown":
        extra = "missing"
    elif case == "foreign":
        # The caller may read this repository, but it belongs to another Workspace than the named one.
        second = await _seed(db)
        world.user = await fetch_user(db, await _member_of_both(db, world.workspace, second.workspace))
        extra = second.repos[0]
    elif case == "inactive":
        extra = (await add_repository(db, world.workspace, "old", is_active=False)).id
    else:
        policy = {"operation_policy": {"read": False}}
        extra = (await add_repository(db, world.workspace, "closed", config_json=policy)).id
    assert await _refused(db, world.user, _arguments(world, repository_ids=[*world.repos, extra])) == 404
    assert traced == []


async def _member_of_both(db, first: str, second: str) -> str:
    from app.models.security.user import UserProject

    member = await seed_member(db, workspace_id=first, role="viewer")
    db.add(UserProject(user_id=member, project_id=second, role="viewer"))
    await db.flush()
    return member


async def test_a_plain_summary_needs_no_work_scope(db, traced):
    world = await _seed(db)
    listed = await tools.mcp_code_graph_summary(db, user=world.user, arguments={"project_id": world.workspace})
    assert {row["id"] for row in listed["repositories"]} == set(world.repos)
    assert traced == []


async def test_the_registered_tool_types_the_new_arguments_and_requires_none():
    server = FastMCP("example")
    tools.register_code_graph_tools(server, None)
    (tool,) = [tool for tool in await server.list_tools() if tool.name == TOOL]
    properties = tool.inputSchema["properties"]
    assert set(properties) == {"repository", "project_id", "work_item_key", "repository_ids"}
    assert not tool.inputSchema.get("required")
    (ids,) = [option for option in properties["repository_ids"]["anyOf"] if option["type"] == "array"]
    assert (ids["minItems"], ids["maxItems"], ids["uniqueItems"], ids["items"]["type"]) == (1, 10, True, "string")
    assert "work_item_key" in tool.description and "repository_ids" in tool.description


async def _protocol_call(world, token: str, **extra) -> tuple[str, bool]:
    arguments = {"project_id": world.workspace, "work_item_key": KEY, "repository_ids": world.repos, **extra}
    answer = (await mcp_request(token, "tools/call", {"name": TOOL, "arguments": arguments}))["result"]
    return answer["content"][0]["text"], bool(answer.get("isError"))


async def test_the_protocol_passes_the_scopes_of_the_token_and_records_the_call(db, monkeypatch, traced):
    _native(db, monkeypatch)
    world = await _seed(db)
    token = await native_token(db, user_id=world.user.id, scopes=list(WORK_SCOPES))
    text, failed = await _protocol_call(world, token)
    assert not failed, text
    assert json.loads(text)["status"] == "direct_evidence" and len(traced) == 1
    details = await db.scalar(select(AuditLog.details).where(AuditLog.action == f"MCP knowledge tool {TOOL}"))
    assert (details["arguments"]["work_item_key"], details["arguments"]["repository_ids"]) == (KEY, world.repos)


async def test_an_argument_cannot_widen_the_scopes_of_the_token(db, monkeypatch, traced):
    _native(db, monkeypatch)
    world = await _seed(db)
    token = await native_token(db, user_id=world.user.id, scopes=["knowledge:read"])
    text, failed = await _protocol_call(world, token, _grant_scopes=list(WORK_SCOPES))
    assert failed and "work:manage" in text, text
    assert traced == []


async def test_read_only_server_trace_is_bound_to_the_verified_person_and_workspace(db, traced):
    from app.services.mcp_code_graph_delivery import verified_trace_turn
    from app.services.mcp_code_graph_tools import mcp_code_graph_summary

    world = await _seed(db)
    args = _arguments(world, _grant_scopes=("knowledge:read", "read"))
    expected = (str(world.user.id), world.workspace)
    assert await _refused(db, world.user, {**args, "verified_trace_turn": expected}) == 403
    for turn in (("other", world.workspace), (str(world.user.id), "other"), expected):
        reset = verified_trace_turn.set(turn)
        try:
            if turn != expected:
                assert await _refused(db, world.user, args) == 403
            else:
                assert await _refused(db, world.user, {**args, "_grant_scopes": ["knowledge:read"]}) == 403
                await mcp_code_graph_summary(db, user=world.user, arguments=args)
        finally:
            verified_trace_turn.reset(reset)
    assert len(traced) == 1
