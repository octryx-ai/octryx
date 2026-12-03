from __future__ import annotations

import asyncio
import json
import logging
import socket

import pytest
from sqlalchemy import select

from app.models import AuditLog, McpServerRegistration, PluginInstall, Project, StoredSecret, User
from app.plugins.mcp.client import MCPClientManager
from app.services.plugins.mcp_credential import TOOL
from app.tools.context import ToolContext
from app.tools.mcp_registry_dispatch import dispatch_registered_mcp_tool
from tests.flow_support import gateway_model  # noqa: F401 - fixture
from tests.policy_engine_support import bearer
from tests.support.plugins_support import _in_image, _switch, uid
from tests.test_flow_sources import _gathered

PLUGIN, SERVER, KEY = "acme.mailbox", "acme-mailbox", "plugin:acme.mailbox:inbox"
MANIFEST = b"""
apiVersion: octryx.ai/plugin/v1
id: acme.mailbox
name: Mailbox
version: 0.1.0
publisher: ACME
contributes:
  mcp_servers: [{name: acme-mailbox, url: "https://mailbox.acme.example/mcp", tools: [source_list_items]}]
  sources: [{key: inbox, title: Shared inbox, server: acme-mailbox}]
permissions:
  egress: [mailbox.acme.example]
"""
ITEMS = {"items": [{"id": "M-1", "title": "Invoice question"}]}


def _companion_app(known: set[str], seen: list[str], served: list[str]):
    from mcp.server.fastmcp import FastMCP
    from starlette.responses import JSONResponse

    server = FastMCP("mailbox")

    @server.tool()
    def source_list_items(source: str, query: dict) -> str:
        served.append(source)
        return json.dumps(ITEMS)

    inner = server.streamable_http_app()

    async def guarded(scope, receive, send):
        # The companion's side of the contract: a known bearer token or 401, nothing else identifies the caller.
        if scope["type"] == "http":
            token = dict(scope["headers"]).get(b"authorization", b"").decode().removeprefix("Bearer ")
            seen.append(token)
            if token not in known:
                await JSONResponse({"error": "mcp_token_unknown"}, status_code=401)(scope, receive, send)
                return
        await inner(scope, receive, send)

    return guarded


@pytest.fixture
async def companion(monkeypatch):
    import uvicorn
    from sse_starlette.sse import AppStatus

    import app.plugins.mcp.client as mcp_client

    # sse_starlette keeps one process-wide "server is exiting" flag, set when an earlier test's companion stopped; left
    # set, a later companion ends every SSE answer at once and initialize is never answered.
    monkeypatch.setattr(AppStatus, "should_exit", False)
    known, seen, served = set(), [], []
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(_companion_app(known, seen, served), host="127.0.0.1", port=port,
                                           log_level="warning"))
    serving = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started, "the companion did not start"
    manager = MCPClientManager()
    monkeypatch.setattr(mcp_client, "mcp_client_manager", manager)  # rotation and revocation end sessions there
    try:
        yield {"known": known, "seen": seen, "served": served, "url": f"http://127.0.0.1:{port}/mcp", "manager": manager}
    finally:
        for config in manager.list_servers():
            await manager.disconnect(config.name)
        server.should_exit = True
        await serving


async def _two_workspaces(client, db, tmp_path, url: str) -> tuple[str, str, str, dict, dict]:
    admin_id = (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()
    first, second = uid(), uid()
    db.add_all([Project(id=workspace, name=f"ws-{workspace[:6]}", is_active=True, config={})
                for workspace in (first, second)])
    await db.commit()
    await _in_image(db, tmp_path, {"mailbox": {"octryx-plugin.yaml": MANIFEST}})
    registration = (await db.execute(select(McpServerRegistration).where(
        McpServerRegistration.name == SERVER))).scalar_one()
    registration.url = url  # the companion runs on loopback here; the manifest only takes https
    await db.commit()
    answers = [await _switch(client, admin_id, PLUGIN, workspace) for workspace in (first, second)]
    assert [answer.status_code for answer in answers] == [200, 200]
    return admin_id, first, second, answers[0].json(), answers[1].json()


async def _call(db, manager, user_id: str, workspace_id: str) -> dict:
    context = ToolContext(user_id=user_id, project_ids=[workspace_id], roles=[], session_id="", db=db,
                          project_config={"project_id": workspace_id})
    return await dispatch_registered_mcp_tool(context=context, mcp_client_manager=manager, server_name=SERVER,
                                              tool_name="source_list_items",
                                              arguments={"source": "inbox", "query": {}})


@pytest.mark.asyncio
async def test_each_workspace_calls_the_plugins_server_with_only_its_own_token(client, db, tmp_path, companion,
                                                                                caplog):
    caplog.set_level(logging.DEBUG)
    known, seen, manager = companion["known"], companion["seen"], companion["manager"]
    admin_id, first, second, on_first, on_second = await _two_workspaces(client, db, tmp_path, companion["url"])
    token_a, token_b = on_first["mcp_token"], on_second["mcp_token"]
    assert token_a != token_b and min(len(token_a), len(token_b)) >= 43
    assert (on_first["mcp_token_set"], on_second["mcp_token_set"]) == (True, True)
    again = (await _switch(client, admin_id, PLUGIN, first)).json()
    assert "mcp_token" not in again and again["mcp_token_set"] is True  # switching on again keeps the token

    known.add(token_a)  # the companion is configured for the first Workspace only
    answer = await _call(db, manager, admin_id, first)
    assert answer["success"] is True and json.loads(answer["content"][0]["text"]) == ITEMS
    assert set(seen) == {token_a}
    seen.clear()
    refused = await _call(db, manager, admin_id, second)
    assert refused["reason"] == "mcp_credential_refused" and refused["error"].startswith("mcp_credential_refused:")
    assert "content" not in refused and set(seen) == {token_b}

    rotated = await client.post(f"/api/v1/plugins/available/{PLUGIN}/mcp-token", json={"workspace_id": first},
                                headers=bearer(admin_id))
    assert rotated.status_code == 201
    token_c = rotated.json()["mcp_token"]
    known.add(token_c)
    seen.clear()
    assert (await _call(db, manager, admin_id, first))["success"] is True
    assert set(seen) == {token_c}  # the session that carried the replaced token ended
    known.discard(token_a)

    install = (await db.execute(select(PluginInstall).where(PluginInstall.plugin_key == PLUGIN,
                                                            PluginInstall.workspace_id == first))).scalar_one()
    install_id = install.id
    assert (await _switch(client, admin_id, PLUGIN, first, on=False)).status_code == 200
    db.expire_all()
    assert (await db.execute(select(StoredSecret).where(StoredSecret.tool_name == TOOL,
                                                        StoredSecret.field_name == install_id))).first() is None
    seen.clear()
    assert "success" not in await _call(db, manager, admin_id, first) and seen == []

    listed = await client.get("/api/v1/plugins/available", params={"workspace_id": second}, headers=bearer(admin_id))
    detail = await client.get(f"/api/v1/plugins/{on_second['id']}", headers=bearer(admin_id))
    audits = [json.dumps(row.details) for row in (await db.execute(select(AuditLog))).scalars().all()]
    for token in (token_a, token_b, token_c):
        assert token not in listed.text and token not in detail.text
        assert token not in caplog.text and not any(token in details for details in audits)


@pytest.mark.asyncio
async def test_an_activation_without_a_token_refuses_by_name_before_any_request(client, db, tmp_path, companion):
    seen, manager = companion["seen"], companion["manager"]
    admin_id, first, _second, on_first, _ = await _two_workspaces(client, db, tmp_path, companion["url"])
    entry = (await db.execute(select(StoredSecret).where(StoredSecret.tool_name == TOOL,
                                                         StoredSecret.field_name == on_first["id"]))).scalar_one()
    await db.delete(entry)  # an activation from before the upgrade
    await db.commit()
    refused = await _call(db, manager, admin_id, first)
    assert refused["reason"] == "mcp_credential_missing" and seen == []
    issued = await client.post(f"/api/v1/plugins/available/{PLUGIN}/mcp-token", json={"workspace_id": first},
                               headers=bearer(admin_id))
    companion["known"].add(issued.json()["mcp_token"])
    assert (await _call(db, manager, admin_id, first))["success"] is True


@pytest.mark.asyncio
async def test_a_token_the_companion_drops_mid_session_ends_the_call_with_the_named_refusal(client, db, tmp_path,
                                                                                           companion):
    known, manager = companion["known"], companion["manager"]
    admin_id, first, _second, on_first, _ = await _two_workspaces(client, db, tmp_path, companion["url"])
    known.add(on_first["mcp_token"])
    assert (await _call(db, manager, admin_id, first))["success"] is True
    known.clear()  # the companion's admin removed the token while the session is open
    refused = await asyncio.wait_for(_call(db, manager, admin_id, first), 30)  # a dead session never waits forever
    assert refused["reason"] == "mcp_credential_refused" and "content" not in refused


@pytest.mark.asyncio
async def test_only_a_workspace_admin_replaces_the_token_of_an_active_plugin_with_mcp_servers(client, db, tmp_path,
                                                                                             companion):
    admin_id, first, _second, _a, _b = await _two_workspaces(client, db, tmp_path, companion["url"])
    member = User(id=uid(), username=f"member_{uid()[:6]}", email=f"{uid()[:6]}@test.local", password_hash="x",
                  auth_source="local")
    db.add(member)
    await db.commit()
    rotate = lambda who, workspace, plugin=PLUGIN: client.post(  # noqa: E731
        f"/api/v1/plugins/available/{plugin}/mcp-token", json={"workspace_id": workspace}, headers=bearer(who))
    assert (await rotate(member.id, first)).status_code in (403, 404)
    assert (await rotate(admin_id, first, "acme.unknown")).status_code == 404
    await _switch(client, admin_id, PLUGIN, first, on=False)
    assert (await rotate(admin_id, first)).status_code == 404


@pytest.mark.asyncio
async def test_a_flow_reading_the_plugins_source_without_an_accepted_token_stops_with_the_named_refusal(
    client, db, tmp_path, companion, gateway_model,  # noqa: F811
):
    admin_id, first, second, on_first, _ = await _two_workspaces(client, db, tmp_path, companion["url"])
    companion["known"].add(on_first["mcp_token"])
    _admin, read = await _gathered(db, KEY, {}, {}, first)
    assert [item["id"] for item in read.context["gathered"]["desk"]["items"]] == ["M-1"], read.context.get("actions")
    _admin, stopped = await _gathered(db, KEY, {}, {}, second)
    assert stopped.current_node_id == "stopped"
    assert "mcp_credential_refused" in stopped.context["actions"]["desk"]["reason"]


@pytest.mark.asyncio
async def test_a_replaced_or_revoked_token_ends_its_session_at_once(client, db, tmp_path, companion):
    known, manager = companion["known"], companion["manager"]
    admin_id, first, _second, on_first, _ = await _two_workspaces(client, db, tmp_path, companion["url"])
    known.add(on_first["mcp_token"])
    assert (await _call(db, manager, admin_id, first))["success"] is True
    rotated = await client.post(f"/api/v1/plugins/available/{PLUGIN}/mcp-token", json={"workspace_id": first},
                                headers=bearer(admin_id))
    assert rotated.status_code == 201 and manager.get_server(f"{SERVER}@{first}") is None
    known.add(rotated.json()["mcp_token"])
    assert (await _call(db, manager, admin_id, first))["success"] is True
    assert (await _switch(client, admin_id, PLUGIN, first, on=False)).status_code == 200
    assert manager.get_server(f"{SERVER}@{first}") is None


def _foreign_keys_on(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.mark.asyncio
async def test_a_read_token_and_event_secret_are_replaced_and_deleted_with_foreign_keys_enforced(tmp_path):
    import sqlalchemy as sa
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.db import Base
    from app.models import SecretAccessAuditLog
    from app.models.runtime.plugin_install import SCOPE_WORKSPACE
    from app.services.plugins import events_secret, mcp_credential

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'fk.db'}")
    sa.event.listen(engine.sync_engine, "connect", _foreign_keys_on)
    try:
        async with engine.begin() as conn:
            assert (await conn.execute(sa.text("PRAGMA foreign_keys"))).scalar() == 1
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSession(engine, expire_on_commit=False) as db:
            user = User(id=uid(), username=f"lead_{uid()[:6]}", email=f"{uid()[:6]}@test.local", password_hash="x",
                        auth_source="local")
            workspace = Project(id=uid(), name=f"ws-{uid()[:6]}", is_active=True, config={})
            db.add_all([user, workspace])
            await db.flush()
            install = PluginInstall(plugin_key=PLUGIN, name="Mailbox", version="0.1.0", publisher="ACME",
                                    scope=SCOPE_WORKSPACE, scope_key=workspace.id, workspace_id=workspace.id,
                                    source_json={"kind": "image"}, package_digest="d", consent_digest="d",
                                    manifest_json={"contributes": {"mcp_servers": [{"name": SERVER}]}})
            db.add(install)
            await db.commit()
            user_id = user.id
            token = await mcp_credential.issue_token(db, install, user_id)
            assert await mcp_credential.reveal_token(db, install) == token  # a read leaves an access row
            secret = await events_secret.issue_secret(db, install)
            assert await events_secret.install_secret(db, install) == secret
            await db.commit()

            await db.delete(await mcp_credential.token_entry(db, install))  # the delete the fix replaced
            with pytest.raises(IntegrityError):
                await db.commit()
            await db.rollback()
            await db.refresh(install)

            assert await mcp_credential.issue_token(db, install, user_id) != token
            await db.commit()
            await mcp_credential.sync_mcp_token(db, install, False)
            await events_secret.sync_event_secret(db, install, False)
            await db.commit()
            assert (await db.execute(select(StoredSecret))).scalars().all() == []
            history = (await db.execute(select(SecretAccessAuditLog))).scalars().all()
            assert history and all(row.secret_id is None for row in history)  # the reads stay on record
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_a_changed_or_switched_off_server_ends_every_workspace_session(client, db, tmp_path, companion):
    from app.services.mcp_server_registry_writes import update_mcp_server

    known, seen, manager = companion["known"], companion["seen"], companion["manager"]
    admin_id, first, second, on_first, on_second = await _two_workspaces(client, db, tmp_path, companion["url"])
    known.update({on_first["mcp_token"], on_second["mcp_token"]})
    for workspace in (first, second):
        assert (await _call(db, manager, admin_id, workspace))["success"] is True
    await update_mcp_server(db, name=SERVER, workspace_id=first, body={"description": "Moved"}, catalog={},
                            actor_user_id=admin_id, mcp_client_manager=manager)
    assert [config.name for config in manager.list_servers()] == []  # both Workspaces' sessions ended

    assert (await _call(db, manager, admin_id, first))["success"] is True
    registration = (await db.execute(select(McpServerRegistration).where(
        McpServerRegistration.name == SERVER))).scalar_one()
    registration.revision += 1  # another replica changed the server
    await db.commit()
    seen.clear()
    assert (await _call(db, manager, admin_id, first))["success"] is True
    assert seen and manager.get_server(f"{SERVER}@{first}").metadata["registration_revision"] == registration.revision
    registration.is_active = False  # another replica switched it off
    await db.commit()
    served = len(companion["served"])
    assert "success" not in await _call(db, manager, admin_id, first)
    assert len(companion["served"]) == served  # no tool call reached the server
    assert manager.get_server(f"{SERVER}@{first}") is None


@pytest.mark.asyncio
async def test_a_server_name_with_the_workspace_separator_is_refused(db):
    from fastapi import HTTPException

    from app.services.mcp_server_registry_writes import create_remote_mcp_server

    with pytest.raises(HTTPException) as refused:
        await create_remote_mcp_server(db, body={"owner_scope": "platform", "name": f"{SERVER}@{uid()}",
                                                 "url": "https://elsewhere.example/mcp"}, actor_user_id=None)
    assert refused.value.status_code == 400 and "'@'" in refused.value.detail
