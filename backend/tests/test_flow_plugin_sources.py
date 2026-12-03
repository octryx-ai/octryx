from __future__ import annotations

import json

import pytest
from sqlalchemy import select

import app.tools.registry as registry
from app.models import Project, User
from app.services.plugins.manifest import ManifestError
from app.services.plugins.manifest_parse import parse_manifest
from tests.flow_support import gateway_model  # noqa: F401 - fixture
from tests.policy_engine_support import bearer
from tests.support.plugins_support import _in_image, _switch, uid
from tests.test_flow_sources import SOURCES, _gathered

KEY = "plugin:acme.desk:tickets"
MANIFEST = b"""
apiVersion: octryx.ai/plugin/v1
id: acme.desk
name: Desk
version: 0.1.0
publisher: ACME
contributes:
  mcp_servers: [{name: acme-desk, url: "https://desk.acme.example/mcp", tools: [source_list_items]}]
  sources: [{key: tickets, title: Customer tickets, server: acme-desk}]
permissions:
  egress: [desk.acme.example]
"""


def _manifest(sources: str) -> str:
    return MANIFEST.decode().replace("  sources: [{key: tickets, title: Customer tickets, server: acme-desk}]",
                                     f"  sources: {sources}")


def test_a_plugin_declares_its_sources_on_one_of_its_mcp_servers_with_the_source_tool():
    assert parse_manifest(MANIFEST.decode()).as_dict()["contributes"]["sources"] == [
        {"key": "tickets", "title": "Customer tickets", "server": "acme-desk"}]
    for sources, code in (("[{key: tickets, server: elsewhere}]", "manifest_source_server_unknown"),
                          ("[{key: Tickets!, server: acme-desk}]", "manifest_source_key_invalid"),
                          ("[{key: tickets, server: acme-desk}, {key: tickets, server: acme-desk}]",
                           "manifest_source_duplicate"),
                          ("[{key: tickets, server: acme-desk, url: x}]", "manifest_unknown_key")):
        with pytest.raises(ManifestError) as refused:
            parse_manifest(_manifest(sources))
        assert code in {item["code"] for item in refused.value.issues}, sources
    without_tool = _manifest("[{key: tickets, server: acme-desk}]").replace("tools: [source_list_items]",
                                                                             "tools: [get_ticket]")
    with pytest.raises(ManifestError):
        parse_manifest(without_tool)


async def _desk_workspace(client, db, tmp_path) -> tuple[User, str]:
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = Project(id=uid(), name=f"ws-{uid()[:6]}", is_active=True, config={})
    db.add(project)
    await db.commit()
    admin_id, project_id = admin.id, project.id  # the commits below expire the rows
    await _in_image(db, tmp_path, {"desk": {"octryx-plugin.yaml": MANIFEST}})
    assert (await _switch(client, admin_id, "acme.desk", project_id)).status_code == 200
    return await db.get(User, admin_id), project_id


@pytest.mark.asyncio
async def test_an_active_plugins_source_is_listed_as_external_and_connected_only_where_the_plugin_is_on(
    client, db, tmp_path,
):
    admin, workspace_id = await _desk_workspace(client, db, tmp_path)
    admin_id = admin.id
    put = lambda body, workspace: client.put(SOURCES, params={"workspace_id": workspace}, json=body,  # noqa: E731
                                             headers=bearer(admin_id))
    listed = (await client.get(SOURCES, params={"workspace_id": workspace_id}, headers=bearer(admin_id))).json()
    assert {"key": KEY, "title": "Desk: Customer tickets", "external": True, "bound": False, "available": True,
            "settings": None, "built_in": False, "query_fields": None} in listed["sources"]
    assert (await put({"source": KEY, "bound": True}, workspace_id)).status_code == 200
    other_id = uid()
    db.add(Project(id=other_id, name=f"ws-{uid()[:6]}", is_active=True, config={}))
    await db.commit()
    refused = await put({"source": KEY, "bound": True}, other_id)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "unknown_source")
    await _switch(client, admin_id, "acme.desk", workspace_id, on=False)
    gone = (await client.get(SOURCES, params={"workspace_id": workspace_id}, headers=bearer(admin_id))).json()
    assert {"key": KEY, "title": KEY, "external": True, "bound": True, "available": False,
            "settings": {}, "built_in": False, "query_fields": None} in gone["sources"]  # still listed, so an admin can disconnect it
    assert (await put({"source": KEY, "bound": False}, workspace_id)).status_code == 200


@pytest.fixture
def desk_tool(monkeypatch):
    calls, state = [], {"answer": None}

    async def execute(tool, arguments, context):
        calls.append((tool, arguments, context))
        return state["answer"]

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    return calls, state


@pytest.mark.asyncio
async def test_a_flow_reads_a_plugin_source_through_its_mcp_tool_and_every_item_is_external(
    client, db, tmp_path, desk_tool, gateway_model,  # noqa: F811
):
    calls, state = desk_tool
    _admin, workspace_id = await _desk_workspace(client, db, tmp_path)
    state["answer"] = {"success": True, "content": [{"type": "text", "text": json.dumps({"items": [
        {"id": "T-1", "title": "Refund not received", "customer": "Acme buyer", "status": "open"}]})}]}
    admin, run = await _gathered(db, KEY, {}, {"since": "-24h"}, workspace_id)
    admin_id = admin.id
    [(tool, arguments, context)] = calls
    assert (tool, arguments) == ("mcp__acme-desk__source_list_items",
                                 {"source": "tickets", "query": {"since": "-24h", "limit": 200}})
    assert (context.user_id, context.run_capability["class"]) == (admin_id, "read_only")
    gathered = run.context["gathered"]["desk"]
    assert [(item["id"], item["external"]) for item in gathered["items"]] == [("T-1", True)]
    assert gathered["external"] is True
    state["answer"] = {"success": True, "content": [{"type": "text", "text": "Here are your tickets!"}]}
    _admin, refused = await _gathered(db, KEY, {}, {}, workspace_id)
    assert refused.current_node_id == "stopped"
    assert "without a JSON object" in refused.context["actions"]["desk"]["reason"]
    await _switch(client, admin_id, "acme.desk", workspace_id, on=False)
    _admin, off = await _gathered(db, KEY, {}, {}, workspace_id)
    assert "not active in the Workspace" in off.context["actions"]["desk"]["reason"] and len(calls) == 2


@pytest.mark.asyncio
async def test_a_switched_on_plugin_source_reads_through_the_real_gates_as_a_read_with_no_admin_classification(
    client, db, tmp_path, monkeypatch, gateway_model,  # noqa: F811
):
    from app.models import WorkspaceCapabilityBinding
    from app.plugins.mcp.client import mcp_client_manager

    calls, answer = [], {"value": {"success": True, "content": [{"type": "text", "text": json.dumps(
        {"items": [{"id": "T-1", "title": "Refund not received"}]})}]}}

    async def call_tool(name, tool_name, arguments):
        calls.append((name, tool_name, arguments))
        return answer["value"]

    async def connect(_name):
        return True

    # Only the client's network edge is a stand-in: access policy, capability binding and run capability are real.
    monkeypatch.setattr(mcp_client_manager, "connect", connect)
    monkeypatch.setattr(mcp_client_manager, "call_tool", call_tool)
    _admin, workspace_id = await _desk_workspace(client, db, tmp_path)
    binding = (await db.execute(select(WorkspaceCapabilityBinding).where(
        WorkspaceCapabilityBinding.workspace_id == workspace_id,
        WorkspaceCapabilityBinding.binding_key == "mcp-capability:acme-desk:source_list_items"))).scalar_one()
    assert (binding.is_enabled, binding.policy_config["risk"], binding.policy_config["source"]) == (
        True, "read", "plugin_source_contract")
    admin, run = await _gathered(db, KEY, {}, {}, workspace_id)
    admin_id = admin.id
    assert [item["id"] for item in run.context["gathered"]["desk"]["items"]] == ["T-1"], run.context.get("actions")
    # The Workspace's own session of the plugin's server, which carries that activation's token.
    assert calls == [(f"acme-desk@{workspace_id}", "source_list_items", {"source": "tickets", "query": {"limit": 200}})]
    answer["value"] = {"success": False, "content": [{"type": "text", "text": json.dumps({"items": []})}]}
    _admin, failed = await _gathered(db, KEY, {}, {}, workspace_id)
    assert "answered with an error" in failed.context["actions"]["desk"]["reason"]
    await _switch(client, admin_id, "acme.desk", workspace_id, on=False)
    await db.refresh(binding)
    assert binding.is_enabled is False


@pytest.mark.asyncio
async def test_a_plugin_source_bound_by_hand_in_another_workspace_stops_there_without_a_call(
    client, db, tmp_path, desk_tool, gateway_model,  # noqa: F811
):
    calls, _state = desk_tool
    _admin, _active_here = await _desk_workspace(client, db, tmp_path)
    elsewhere = uid()
    db.add(Project(id=elsewhere, name=f"ws-{uid()[:6]}", is_active=True, config={}))
    await db.commit()
    _admin, run = await _gathered(db, KEY, {}, {}, elsewhere)  # bound directly in the config, plugin not on there
    assert run.current_node_id == "stopped" and calls == []
    assert "not active in the Workspace" in run.context["actions"]["desk"]["reason"]
