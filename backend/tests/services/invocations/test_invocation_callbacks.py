from __future__ import annotations

import json

import httpx
import pytest

from app.models.integration import Invocation
from app.services.workspace_integrations.invocations import callbacks
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.invocations.invocation_support import integration_key, scripted_starts

pytestmark = pytest.mark.asyncio
HOST = "hooks.example.com"


async def _callback_integration(client, auth_headers, workspace_id: str) -> tuple[dict, dict, str]:
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    base = f"/api/v1/workspaces/{workspace_id}/integrations/{integration['id']}"
    assert (await client.patch(base, json={"callback_hosts": [HOST]}, headers=auth_headers)).status_code == 200
    secret = (await client.post(f"{base}/callback-secret", headers=auth_headers)).json()["callback_secret"]
    return integration, key, secret


def _recording_transport(monkeypatch, status: int = 200) -> list[httpx.Request]:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(status)

    monkeypatch.setattr(callbacks, "egress_transport", lambda _connection: httpx.MockTransport(handler))
    return sent


async def _finished_invocation(client, db, key, workspace_id: str, monkeypatch, url: str) -> str:
    scripted_starts(monkeypatch, {}, status="succeeded")
    response = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations", json={
        "target": {"kind": "agent", "key": "agent-0001"}, "input": {"prompt": "x"}, "callback": url}, headers=key)
    assert response.status_code == 202, response.text
    return response.json()["id"]


async def test_the_callback_arrives_signed_once_the_invocation_ends(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key, secret = await _callback_integration(client, auth_headers, workspace_id)
    sent = _recording_transport(monkeypatch)
    invocation_id = await _finished_invocation(client, db, key, workspace_id, monkeypatch, f"https://{HOST}/done")

    assert await callbacks.process_invocation_callbacks(db) == 1
    [request] = sent
    body = request.content
    assert request.headers["x-octryx-signature"] == callbacks.signature(
        secret, request.headers["x-octryx-timestamp"], body)
    assert json.loads(body)["invocation"]["id"] == invocation_id
    db.expire_all()
    assert (await db.get(Invocation, invocation_id)).callback_state == "sent"
    assert await callbacks.process_invocation_callbacks(db) == 0


async def test_a_failed_callback_is_retried_later(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key, _secret = await _callback_integration(client, auth_headers, workspace_id)
    _recording_transport(monkeypatch, status=503)
    invocation_id = await _finished_invocation(client, db, key, workspace_id, monkeypatch, f"https://{HOST}/done")
    await callbacks.process_invocation_callbacks(db)
    db.expire_all()
    invocation = await db.get(Invocation, invocation_id)
    assert (invocation.callback_state, invocation.callback_attempts) == ("pending", 1)
    assert invocation.callback_next_at is not None


async def test_a_callback_goes_only_to_an_allowed_host(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key, _secret = await _callback_integration(client, auth_headers, workspace_id)
    scripted_starts(monkeypatch, {})
    for url, code in (("https://elsewhere.example.com/x", "callback_host_not_allowed"),
                      (f"http://{HOST}/x", "callback_url_invalid")):
        response = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations", json={
            "target": {"kind": "agent", "key": "a"}, "input": {"prompt": "x"}, "callback": url}, headers=key)
        assert response.status_code == 422 and response.json()["detail"]["code"] == code, url


async def test_a_callback_needs_a_callback_secret(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    scripted_starts(monkeypatch, {})
    response = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations", json={
        "target": {"kind": "agent", "key": "a"}, "input": {"prompt": "x"}, "callback": f"https://{HOST}/x"},
        headers=key)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "callback_not_configured"


async def test_a_host_removed_since_the_start_takes_no_callback(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key, _secret = await _callback_integration(client, auth_headers, workspace_id)
    sent = _recording_transport(monkeypatch)
    invocation_id = await _finished_invocation(client, db, key, workspace_id, monkeypatch, f"https://{HOST}/done")
    base = f"/api/v1/workspaces/{workspace_id}/integrations/{integration['id']}"
    assert (await client.patch(base, json={"callback_hosts": []}, headers=auth_headers)).status_code == 200
    await callbacks.process_invocation_callbacks(db)
    db.expire_all()
    assert sent == [] and (await db.get(Invocation, invocation_id)).callback_state == "failed"


async def test_one_callback_that_cannot_be_sent_never_holds_up_the_others(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key, _secret = await _callback_integration(client, auth_headers, workspace_id)
    sent = _recording_transport(monkeypatch)
    broken = await _finished_invocation(client, db, key, workspace_id, monkeypatch, f"https://{HOST}/broken")
    fine = await _finished_invocation(client, db, key, workspace_id, monkeypatch, f"https://{HOST}/fine")
    send = callbacks._send

    async def failing_for_one(session, invocation):
        if invocation.id == broken:
            raise RuntimeError("the secret could not be read")
        await send(session, invocation)

    monkeypatch.setattr(callbacks, "_send", failing_for_one)
    await callbacks.process_invocation_callbacks(db)
    db.expire_all()
    assert [request.url.path for request in sent] == ["/fine"]
    assert ((await db.get(Invocation, broken)).callback_state, (await db.get(Invocation, fine)).callback_state) == (
        "failed", "sent")


async def test_long_running_invocations_past_one_batch_are_all_looked_at_in_turn(client, auth_headers, db,
                                                                                  monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key, _secret = await _callback_integration(client, auth_headers, workspace_id)
    scripted_starts(monkeypatch, {}, status="running")
    ids = [(await client.post(f"/api/v1/workspaces/{workspace_id}/invocations", json={
        "target": {"kind": "agent", "key": "agent-0001"}, "input": {"prompt": f"x{index}"},
        "callback": f"https://{HOST}/done"}, headers=key)).json()["id"] for index in range(3)]
    looked: list[str] = []
    refresh = callbacks.refresh

    async def recorded(session, invocation):
        looked.append(invocation.id)
        return await refresh(session, invocation)

    monkeypatch.setattr(callbacks, "BATCH", 2)
    monkeypatch.setattr(callbacks, "refresh", recorded)
    await callbacks.process_invocation_callbacks(db)
    await callbacks.process_invocation_callbacks(db)
    assert set(looked) == set(ids)  # the third one is not starved behind the first two
