"""A managed MCP call stores its handler's elapsed time with its one activity row, and the HTTP request's correlation
in its audit details, never as the row's ``request_id``."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import event, select

from app.middleware.context import RequestContextMiddleware
from app.models import AuditLog, Project, ToolCall
from app.services import mcp_knowledge_calls, mcp_knowledge_protocol
from app.services.knowledge.retrieval.stage_timing import timed_stage
from app.services.mcp_governed_caller import WORKSPACE_HEADER, McpCaller
from app.services.mcp_governed_dispatch import GOVERNED_MCP_TOOLS, run_governed_mcp_tool
from app.tool_contracts import handler_clock
from app.tool_contracts.handler_clock import HandlerClock
from app.tools.registry import TOOL_REGISTRY
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.services.governance.test_session_mcp_change_tools import _call, _world
from tests.support.oauth_test_utils import obtain_oauth_tokens

pytestmark = pytest.mark.asyncio
CORRELATION = "check-correlation-1"
LEDGER_CALLS = {"knowledge_search": {"query": "example"}, "knowledge_read": {"evidence_key": "example"}}
GRAPH_CALLS = {name: {"repository": "example", "query": "handler"}
               for name in ("code_graph_search", "code_graph_impact")}


@pytest.fixture
def clock(monkeypatch):
    # Only a handler moves this clock, so the stored time is exactly the handler's.
    now = SimpleNamespace(value=100.0)
    monkeypatch.setattr(handler_clock, "monotonic", lambda: now.value)
    return now


@pytest.fixture
def correlated(monkeypatch):
    create = mcp_knowledge_protocol.create_knowledge_mcp_protocol_app

    def create_correlated():
        app = create()
        app.add_middleware(RequestContextMiddleware)
        return app

    monkeypatch.setattr(mcp_knowledge_protocol, "create_knowledge_mcp_protocol_app", create_correlated)


def _ledger_handler(clock, *, fails: bool = False):
    async def execute(_params, _context):
        with timed_stage("rerank"), timed_stage("unlisted"):
            clock.value += 0.25
        if fails:
            raise RuntimeError("example failure")
        return {"state": "ok", "evidence": []}

    return execute


def _graph_handler(clock):
    async def handle(_db, *, user, arguments):
        with timed_stage("rerank"), timed_stage("unlisted"):
            clock.value += 0.25
        return {"matches": []}

    return handle


async def _rows(db, tool_name: str) -> list[ToolCall]:
    return list((await db.scalars(select(ToolCall).where(ToolCall.tool_name == tool_name))).all())


async def _audit_details(db, tool_name: str) -> list[dict]:
    action = f"MCP knowledge tool {tool_name}"
    return list((await db.scalars(select(AuditLog.details).where(AuditLog.action == action))).all())


@pytest.mark.usefixtures("correlated")
@pytest.mark.parametrize("wrapped", [False, True], ids=["direct", "tool_call"])
@pytest.mark.parametrize("name", [*LEDGER_CALLS, *GRAPH_CALLS])
async def test_a_protocol_call_stores_its_handler_time_and_correlation(db, monkeypatch, clock, name, wrapped):
    if name in GRAPH_CALLS:
        monkeypatch.setitem(mcp_knowledge_calls.GRAPH_TOOL_HANDLERS, name, _graph_handler(clock))
    else:
        monkeypatch.setattr(TOOL_REGISTRY[name], "execute", _ledger_handler(clock))
    world = await _world(db, monkeypatch)
    world.headers["X-Request-ID"] = CORRELATION
    arguments = {**LEDGER_CALLS, **GRAPH_CALLS}[name]

    called, sent = ("tool_call", {"name": name, "arguments": arguments}) if wrapped else (name, arguments)
    answer, failed = await _call(world, called, sent)

    assert not failed, answer
    [row] = await _rows(db, name)
    assert (row.duration_ms, row.request_id) == (250, None)
    [details] = await _audit_details(db, name)
    assert details["correlation_id"] == CORRELATION
    assert details["tool_call_id"] == row.id
    assert set(details["retrieval_ms"]) == {"rerank"}
    assert await _rows(db, "tool_call") == []


async def test_a_failing_handler_keeps_its_time(db, monkeypatch, clock):
    monkeypatch.setattr(TOOL_REGISTRY["knowledge_search"], "execute", _ledger_handler(clock, fails=True))
    world = await _world(db, monkeypatch)

    answer, _ = await _call(world, "knowledge_search", LEDGER_CALLS["knowledge_search"])

    assert "error" in answer, answer
    [row] = await _rows(db, "knowledge_search")
    [details] = await _audit_details(db, "knowledge_search")
    assert row.duration_ms == 250
    assert details["tool_call_id"] == row.id
    assert set(details["retrieval_ms"]) == {"rerank"}


async def test_a_refused_call_has_no_handler_time(db, monkeypatch, clock):
    monkeypatch.setattr(TOOL_REGISTRY["knowledge_search"], "execute", _ledger_handler(clock))
    world = await _world(db, monkeypatch, config={"tool_policy": {"denylist": ["knowledge_search"]}})

    refused, _ = await _call(world, "knowledge_search", LEDGER_CALLS["knowledge_search"])

    assert refused["reason"] == "tool_not_offered", refused
    assert [row.duration_ms for row in await _rows(db, "knowledge_search")] == [None]
    [details] = await _audit_details(db, "knowledge_search")
    assert "retrieval_ms" not in details and "tool_call_id" not in details
    assert clock.value == 100.0


async def test_the_http_tool_route_stores_the_same(client, db, monkeypatch, clock):
    monkeypatch.setattr(GOVERNED_MCP_TOOLS["knowledge_search"][0], "execute", _ledger_handler(clock))
    project = (await db.scalars(select(Project).where(Project.name == "acme-orders"))).one()
    tokens = await obtain_oauth_tokens(client)

    response = await client.post(
        "/api/v1/mcp/knowledge/tools/knowledge_search", json={"arguments": LEDGER_CALLS["knowledge_search"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}", WORKSPACE_HEADER: project.id,
                 "X-Request-ID": CORRELATION})

    assert response.status_code == 200 and response.json()["result"]["state"] == "ok", response.text
    [row] = await _rows(db, "knowledge_search")
    assert (row.duration_ms, row.request_id) == (250, None)
    [details] = await _audit_details(db, "knowledge_search")
    assert details["correlation_id"] == CORRELATION
    assert details["tool_call_id"] == row.id
    assert set(details["retrieval_ms"]) == {"rerank"}


async def test_the_time_is_part_of_the_one_insert(db, monkeypatch, clock):
    monkeypatch.setattr(GOVERNED_MCP_TOOLS["knowledge_search"][0], "execute", _ledger_handler(clock))
    workspace = await seed_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="member")
    caller = McpCaller(user_id=member, grant_id="example-grant", scopes=("knowledge:read",), workspace_header=workspace)
    writes: list[str] = []

    def seen(_connection, _cursor, statement, *_rest):
        if "tool_calls" in statement and not statement.lstrip().upper().startswith("SELECT"):
            writes.append(statement.split()[0].upper())

    connection = db.bind.sync_connection
    event.listen(connection, "before_cursor_execute", seen)
    try:
        result = await run_governed_mcp_tool(
            db, caller=caller, tool_name="knowledge_search", arguments=LEDGER_CALLS["knowledge_search"])
        await db.flush()
    finally:
        event.remove(connection, "before_cursor_execute", seen)

    assert result["state"] == "ok" and writes == ["INSERT"]
    assert [row.duration_ms for row in await _rows(db, "knowledge_search")] == [250]


async def test_the_clock_is_empty_until_a_handler_runs_and_sums_repeated_runs(clock):
    measured = HandlerClock()
    assert measured.elapsed_ms is None
    run = measured.timed(_ledger_handler(clock))
    await run({}, None)
    await run({}, None)
    assert measured.elapsed_ms == 500
