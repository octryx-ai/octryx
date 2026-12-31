"""The built platform runtime sends invocation callbacks and checks managed databases, without a test wiring them."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import runtime_setup
from app.models import ConnectorHealth, DatabaseConnector
from app.models.integration import Invocation
from app.services import database_tool_service
from app.services.workspace_integrations.invocations import callbacks
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.invocations.invocation_support import integration_key, scripted_starts

HOST = "hooks.example.com"


@pytest.fixture
def runtime(db, monkeypatch):
    for name in ("configure_persistent_process_runtime", "configure_durable_process_runtime"):
        monkeypatch.setattr(runtime_setup, name, lambda sessions: None)
    return runtime_setup.build_platform_runtime(
        async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False))


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "state"), [(200, "sent"), (503, "pending")])
async def test_the_built_webhook_worker_sends_the_callback(client, auth_headers, db, monkeypatch, runtime,
                                                           status, state):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    base = f"/api/v1/workspaces/{workspace_id}/integrations/{integration['id']}"
    assert (await client.patch(base, json={"callback_hosts": [HOST]}, headers=auth_headers)).status_code == 200
    assert (await client.post(f"{base}/callback-secret", headers=auth_headers)).status_code == 201
    sent: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        return httpx.Response(status)

    monkeypatch.setattr(callbacks, "egress_transport", lambda _connection: httpx.MockTransport(answer))
    scripted_starts(monkeypatch, {}, status="succeeded")
    started = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations", json={
        "target": {"kind": "agent", "key": "agent-0001"}, "input": {"prompt": "x"},
        "callback": f"https://{HOST}/done"}, headers=key)
    assert started.status_code == 202, started.text

    assert await runtime.outbound_webhook_worker.run_once() >= 1
    assert sent == [f"https://{HOST}/done"]
    db.expire_all()
    invocation = await db.get(Invocation, started.json()["id"])
    assert invocation.callback_state == state
    assert (invocation.callback_next_at is not None) is (state == "pending")


@pytest.mark.asyncio
async def test_the_built_health_worker_records_a_managed_database_outage(db, monkeypatch, runtime):
    connector = DatabaseConnector(id=str(uuid.uuid4()), name=f"db-{uuid.uuid4().hex[:6]}", db_type="postgresql",
                                  connection_config={"host": "db.invalid"}, is_active=True)
    db.add(connector)
    await db.commit()
    opened: list[str] = []

    async def unreachable(_db, connector_id):
        opened.append(connector_id)
        return {"ok": False, "summary": "Host not reachable"}

    monkeypatch.setattr(database_tool_service, "test_database_connector", unreachable)
    await runtime.connector_health_worker.run_once()

    assert opened == [connector.id]
    row = (await db.execute(select(ConnectorHealth).where(
        ConnectorHealth.connector_name == f"database:{connector.id}"))).scalar_one()
    assert (row.status, row.error) == ("error", "Host not reachable")
