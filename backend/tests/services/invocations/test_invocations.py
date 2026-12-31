from __future__ import annotations

import uuid

import pytest

from app.models import DeviceJob, DeviceJobApproval, Message, Session
from app.services.content_handling import plan as handling
from app.services.devices.run_trace import device_answer_key
from app.services.workspace_integrations.invocations import inputs
from app.time_utils import utc_now
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.invocations.invocation_support import integration_key, scripted_starts

pytestmark = pytest.mark.asyncio
AGENT = {"kind": "agent", "key": "agent-0001"}


def _url(workspace_id: str) -> str:
    return f"/api/v1/workspaces/{workspace_id}/invocations"


async def _turn(db, principal_id: str, workspace_id: str) -> DeviceJob:
    session = Session(id=str(uuid.uuid4()), user_id=principal_id, project_id=workspace_id, origin="chat")
    db.add(session)
    await db.flush()
    job = DeviceJob(owner_user_id=principal_id, session_id=session.id, workspace_id=workspace_id, folder="/w",
                    profile="governed", status="waiting_runner", turn_id=uuid.uuid4().hex, turn_count=1)
    db.add(job)
    await db.commit()
    return job


async def test_an_agent_invocation_goes_from_queued_to_succeeded_with_its_answer(client, auth_headers, db,
                                                                                 monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    calls = scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})

    started = await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "Summarise OCX-101"}},
                                headers=key)
    assert started.status_code == 202, started.text
    body = started.json()
    assert body["status"] == "queued" and started.headers["location"] == body["status_url"]
    assert calls == [("agent", "agent-0001", {"prompt": "Summarise OCX-101"})]

    job.status = "running"
    await db.commit()
    assert (await client.get(body["status_url"], headers=key)).json()["status"] == "running"

    job.status = "idle"
    db.add(Message(session_id=job.session_id, role="assistant", content="OCX-101 is fixed.",
                   idempotency_key=device_answer_key(job)))
    await db.commit()
    done = (await client.get(body["status_url"], headers=key)).json()
    assert done["status"] == "succeeded"
    assert done["result"]["answer"] == "OCX-101 is fixed." and done["finished_at"]


async def test_an_approval_shows_as_needs_approval_and_the_turn_goes_on_after_it(client, auth_headers, db,
                                                                                monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    job.status = "running"
    approval = DeviceJobApproval(request_id="r1", job_id=job.id, owner_user_id=integration["principal_user_id"],
                                 tool="Bash", expires_at=utc_now())
    db.add(approval)
    await db.commit()
    scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})
    status_url = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "Deploy"}},
                                    headers=key)).json()["status_url"]
    assert (await client.get(status_url, headers=key)).json()["status"] == "needs_approval"
    approval.status = "allowed"
    await db.commit()
    assert (await client.get(status_url, headers=key)).json()["status"] == "running"


async def test_a_turn_stopped_before_it_was_delivered_reads_failed(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})
    status_url = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "Deploy"}},
                                    headers=key)).json()["status_url"]
    job.status, job.turn_state, job.status_reason = "idle", "cancelled", "stopped_by_owner"
    await db.commit()
    stopped = (await client.get(status_url, headers=key)).json()
    assert (stopped["status"], stopped["reason"]["code"]) == ("failed", "turn_cancelled")



async def test_a_turn_that_ended_without_its_answer_reads_failed(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})
    status_url = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "Deploy"}},
                                    headers=key)).json()["status_url"]
    job.status, job.turn_state = "idle", "done"
    await db.commit()
    ended = (await client.get(status_url, headers=key)).json()
    assert (ended["status"], ended["reason"]["code"]) == ("failed", "turn_ended_without_answer")


async def test_the_same_idempotency_key_gives_the_same_invocation(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    calls = scripted_starts(monkeypatch, {})
    request = {"target": AGENT, "input": {"prompt": "Once"}, "idempotency_key": "order-4711"}
    first = await client.post(_url(workspace_id), json=request, headers=key)
    again = await client.post(_url(workspace_id), json=request, headers=key)
    assert (first.status_code, again.status_code) == (202, 200)
    assert first.json()["id"] == again.json()["id"] and len(calls) == 1
    other = await client.post(_url(workspace_id), json={**request, "input": {"prompt": "Twice"}}, headers=key)
    assert other.status_code == 409 and other.json()["detail"]["code"] == "idempotency_conflict"


async def test_an_input_the_content_handling_refuses_is_denied_with_its_reason(client, auth_headers, db,
                                                                              monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    calls = scripted_starts(monkeypatch, {})

    async def refusing(_db, _workspace_id, surface):
        return handling.plan_for({handling.DETECTOR_IBAN: handling.ACTION_REFUSE}, surface)

    monkeypatch.setattr(inputs, "content_handling", refusing)
    response = await client.post(_url(workspace_id), json={
        "target": AGENT, "input": {"prompt": "Pay to DE89370400440532013000"}}, headers=key)
    assert response.status_code == 202
    assert response.json()["status"] == "denied"
    assert response.json()["reason"]["code"] == "content_refused" and calls == []
    from app.models.integration import Invocation

    assert (await db.get(Invocation, response.json()["id"])).input == {}  # refused input is never kept


async def test_a_refused_request_retried_with_its_idempotency_key_is_the_same_invocation(client, auth_headers, db,
                                                                                         monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    scripted_starts(monkeypatch, {})

    async def refusing(_db, _workspace_id, surface):
        return handling.plan_for({handling.DETECTOR_IBAN: handling.ACTION_REFUSE}, surface)

    monkeypatch.setattr(inputs, "content_handling", refusing)
    request = {"target": AGENT, "input": {"prompt": "Pay to DE89370400440532013000"}, "idempotency_key": "pay-1"}
    first = await client.post(_url(workspace_id), json=request, headers=key)
    again = await client.post(_url(workspace_id), json=request, headers=key)
    assert (first.status_code, again.status_code, again.json()["id"]) == (202, 200, first.json()["id"])


async def test_a_key_follows_an_invocation_only_with_its_targets_read_or_start_scope(client, auth_headers, db,
                                                                                     monkeypatch):
    from sqlalchemy import select

    from app.models import User, UserProject
    from tests.services.auth.api_key_support import key_headers

    workspace_id = await seed_workspace(db)
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    db.add(UserProject(user_id=admin.id, project_id=workspace_id, role="owner"))
    await db.commit()
    scripted_starts(monkeypatch, {})
    starter = await key_headers(db, admin.id, ["sessions:write"])
    status_url = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "x"}},
                                    headers=starter)).json()["status_url"]
    assert (await client.get(status_url, headers=starter)).status_code == 200
    assert (await client.get(status_url, headers=await key_headers(db, admin.id, ["sessions:read"]))).status_code == 200
    refused = await client.get(status_url, headers=await key_headers(db, admin.id, ["knowledge:read"]))
    assert refused.status_code == 403 and refused.json()["detail"]["required_scope"] == "sessions:read"


async def test_each_target_needs_its_own_scope(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    scripted_starts(monkeypatch, {})
    refused = await client.post(_url(workspace_id), json={"target": {"kind": "workflow", "key": "triage"}},
                                headers=key)
    assert refused.status_code == 403 and refused.json()["detail"]["required_scope"] == "workflow:execute"


async def test_an_integration_cannot_invoke_in_another_workspace_or_read_foreign_invocations(client, auth_headers, db,
                                                                                            monkeypatch):
    workspace_id, other = await seed_workspace(db), await seed_workspace(db)
    await db.commit()
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    _second, other_key = await integration_key(client, auth_headers, other, ["sessions:write"])
    scripted_starts(monkeypatch, {})
    assert (await client.post(_url(other), json={"target": AGENT, "input": {"prompt": "x"}},
                              headers=key)).status_code == 404
    mine = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "x"}},
                              headers=key)).json()
    assert (await client.get(mine["status_url"], headers=other_key)).status_code == 404


async def test_the_daily_cost_cap_denies_new_invocations(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    capped = await client.patch(f"/api/v1/workspaces/{workspace_id}/integrations/{integration['id']}",
                                json={"daily_cost_cap_usd": 1.5}, headers=auth_headers)
    assert capped.status_code == 200 and capped.json()["daily_cost_cap_usd"] == 1.5
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    job.cost_usd = 2
    await db.commit()
    scripted_starts(monkeypatch, {})
    response = await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "x"}}, headers=key)
    assert response.json()["status"] == "denied"
    assert response.json()["reason"]["code"] == "daily_cost_cap_reached"


async def test_a_person_may_invoke_in_their_workspace_too(client, auth_headers, db, monkeypatch):
    workspace_id = await seed_workspace(db)
    await db.commit()
    scripted_starts(monkeypatch, {})
    response = await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "x"}},
                                 headers=auth_headers)
    assert response.status_code == 202 and response.json()["status"] == "queued"


async def test_an_event_stream_holds_no_database_session_between_its_looks(client, auth_headers, db, monkeypatch):
    from contextlib import asynccontextmanager

    from app.api.routes.integrations import invocations as routes
    from app.db import core as db_core
    from app.models.integration import Invocation
    from app.services.data_access import Viewer
    from app.services.workspace_integrations.invocations.polling import snapshot

    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, ["sessions:write"])
    job = await _turn(db, integration["principal_user_id"], workspace_id)
    scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})
    body = (await client.post(_url(workspace_id), json={"target": AGENT, "input": {"prompt": "Wait"}},
                              headers=key)).json()
    real, open_now, opened, peak = db_core.async_session_factory, [], [], [0]

    @asynccontextmanager
    async def counted():
        open_now.append(1)
        opened.append(1)
        peak[0] = max(peak[0], len(open_now))
        try:
            async with real() as session:
                yield session
        finally:
            open_now.pop()

    monkeypatch.setattr(routes, "EVENT_POLL_SECONDS", 0.01)
    monkeypatch.setattr(routes, "EVENT_MAX_SECONDS", 0.05)
    first = snapshot(await db.get(Invocation, body["id"]))
    viewer = Viewer(integration["principal_user_id"], workspace_id=workspace_id)
    # Swapped and put back here, not with monkeypatch: the client fixture owns this global and resets it on teardown.
    db_core.async_session_factory = counted
    try:
        events = [event async for event in routes._events(integration["principal_user_id"], first, viewer)]
    finally:
        db_core.async_session_factory = real
    assert events[0].startswith("event: status")
    # One short session per look, none held while the stream waits, none left open.
    assert len(opened) >= 3 and peak[0] == 1 and open_now == []
