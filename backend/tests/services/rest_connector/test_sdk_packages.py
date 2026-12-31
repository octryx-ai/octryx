"""External package goes through host grants, the real indexer, MCP and the event pipeline."""

from types import SimpleNamespace

import httpx
import octryx_connectors as sdk
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import RestApiOperation
from app.services.connector_watcher_service.events import _normalize_event
from app.services.knowledge.retrieval.evidence import retrieve_workspace_evidence
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.service import configure_connector
from app.services.rest_connector.connections import create_connection
from app.services.rest_connector.definitions import create_definition, update_definition, update_operation
from app.services.rest_connector.executor import execute_rest_tool, find_operation
from app.services.rest_connector.tool_surface import list_rest_tool_definitions
from app.tool_contracts.context import ToolContext
from app.tool_contracts.metadata import get_tool_definition_metadata
from tests.egress_support import public_source_dns  # noqa: F401
from tests.support.knowledge_source_sync_custom_rest_support import _run, _world, api  # noqa: F401
from tests.support.rest_connector_support import API, SECRET

pytestmark = pytest.mark.usefixtures("public_source_dns")


def sample(monkeypatch, role="agent"):
    spec = sdk.Connector("desk_feed", "Desk", "1.0.0", operations=(
        sdk.Operation("list_docs", "/docs", mcp=True),
        sdk.Operation("private_read", "/details"),
        sdk.Operation("acknowledge", "/ack", "POST", mcp=True),
    ), knowledge=sdk.KnowledgeFeed("list_docs", "id", "title", "version", "body", role=role),
        events=sdk.Events("event.type", "event.id"))
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [SimpleNamespace(name=spec.key, load=lambda: spec)])
    return spec


async def install(db, world, spec):
    definition = await create_definition(db, spec.definition(), actor_user_id=world.alice_id)
    assert definition["source_kind"] == "sdk" and not definition["is_active"]
    await create_connection(db, definition["id"], {"base_url": API, "token": SECRET})
    await update_definition(db, definition["id"], {"is_active": True})
    for op in definition["operations"]:
        await update_operation(db, definition["id"], op["id"], {
            "enabled": True, "grants": [{"role": world.roles.agent}], "records_path": "items"})
    await db.commit()
    return definition


async def test_knowledge_acl_and_mcp_authority(db, api, monkeypatch):  # noqa: F811
    world = await _world(db)
    spec = sample(monkeypatch, world.roles.agent)
    await install(db, world, spec)
    config = validate_config(**spec.knowledge.config(spec.key))
    row = await configure_connector(db, authorized=world.alice, config=config, actor_id=world.alice_id)
    api.answer = lambda request: httpx.Response(200, json={"items": [
        {"id": "A", "title": "Recovery", "version": "1", "body": "Storage failover checklist"}]})
    run = await _run(db, world, row)
    assert run.state == "completed" and run.report["created"] == 1
    for user, expected in [(world.alice, ["Recovery"]), (world.bob, [])]:
        result = await retrieve_workspace_evidence(db, runtime=world.runtime, authorized=user,
                                                   query_text="Storage failover checklist")
        assert [e.source_title for e in result.evidence] == expected
    context = ToolContext(user_id=world.alice_id, project_ids=[world.workspace_id], roles=[world.roles.agent],
                          session_id="test", project_config={"project_id": world.workspace_id}, db=db,
                          run_capability={"class": "read_only", "enforced": True})
    offered = await list_rest_tool_definitions(db, context, mcp=True)
    names = {d["function"]["name"] for d in offered if d["function"]["name"].startswith("rest__desk_feed__")}
    write = "rest__desk_feed__acknowledge"
    assert names == {"rest__desk_feed__list_docs", write}
    assert get_tool_definition_metadata(write).risk == "write"
    before = len(api.requests)
    assert "error" in await execute_rest_tool(write, {}, context)
    assert len(api.requests) == before
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [])
    assert await find_operation(db, write) is None
    assert not any(d["function"]["name"] in names for d in await list_rest_tool_definitions(db, context))


async def test_modified_operation_never_inherits_access(db, monkeypatch):
    world = await _world(db)
    spec = sample(monkeypatch, world.roles.agent)
    definition = await install(db, world, spec)
    operation = (await db.execute(select(RestApiOperation).where(
        RestApiOperation.definition_id == definition["id"], RestApiOperation.op_key == "acknowledge"))).scalar_one()
    name = "rest__desk_feed__acknowledge"
    assert await find_operation(db, name)
    operation.read_only = True
    await db.flush()
    assert await find_operation(db, name) is None
    operation.read_only = False
    operation.path = "/other"
    await db.flush()
    assert await find_operation(db, name) is None


def test_event_envelope_cannot_redirect_scope(monkeypatch):
    spec = sample(monkeypatch)
    watcher = SimpleNamespace(provider_type="sdk." + spec.key, scope_json={"team": "one"},
                              connector_name=spec.key, connector_instance="default")
    payload = {"event": {"id": "42", "type": "review.open"}, "scope": {"team": "two"}}
    event = _normalize_event(watcher, payload, source="webhook")
    assert event["event_type"] == "review.open" and event["external_id"] == "42"
    assert event["scope_json"] == watcher.scope_json
    with pytest.raises(HTTPException):
        _normalize_event(watcher, {}, source="webhook")
    monkeypatch.setattr(sdk, "entry_points", lambda **kw: [])
    with pytest.raises(HTTPException):
        _normalize_event(watcher, payload, source="webhook")
