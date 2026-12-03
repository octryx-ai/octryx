from __future__ import annotations

import json
import time
import uuid

import pytest
from sqlalchemy import func, select

from app.models import Project, TaskRun, TriggerEvent, User
from app.models.integration.webhook import Webhook, WebhookEvent
from app.services.admin.connector import admin_webhook_service
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.inbound_alerts.signature import sign_timestamped
from app.services.pr_review_bot import webhook as bot_webhook
from app.services.pr_review_bot.settings import BotSettings, store_settings
from tests.conftest import send_without_origin
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.phased_workflow_fixtures import join_workspace
from tests.pr_review_bot_flow_support import FIXTURES
from tests.test_flows_api import FLOWS, _body, _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture

ALERT = {"title": "Disk full on db-1", "severity": "critical", "status": "firing", "id": "A-1",
         "details": "raw text that stays on the WebhookEvent", "token": "never-in-an-event"}


async def _webhook(db, *, source_type: str = "generic", project_id: str | None = None, task_id: str | None = None):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    if project_id is None:
        project = Project(name=f"hooks-{uuid.uuid4().hex[:8]}")
        db.add(project)
        await db.flush()
        project_id = project.id
    await join_workspace(db, admin, project_id)
    await db.commit()
    payload = {"name": "Hook", "project_id": project_id, "source_type": source_type,
               **({"task_id": task_id} if task_id else {})}
    return await admin_webhook_service.create_webhook(db, user_id=admin.id, payload=payload)


async def _post(client, hook: dict, payload: dict, *, secret: str | None = None, stamp: str | None = None,
                headers: dict | None = None):
    body = json.dumps(payload).encode()
    stamp = stamp or str(int(time.time()))
    sent = {"Content-Type": "application/json", "X-Webhook-Timestamp": stamp,
            "X-Webhook-Signature": sign_timestamped(secret or hook["secret"], stamp, body), **(headers or {})}
    return await send_without_origin(client, "POST", f"/api/v1/webhooks/{hook['id']}/trigger", content=body,
                                     headers=sent)


async def _workspace_of(db, hook: dict) -> str:
    return (await db.get(Webhook, hook["id"])).project_id


async def _events(db, hook: dict) -> list[TriggerEvent]:
    return list((await db.execute(select(TriggerEvent).where(TriggerEvent.source == hook["id"]))).scalars())


@pytest.mark.asyncio
async def test_a_signed_alert_is_one_verified_event_without_its_raw_payload_and_a_replay_or_forgery_adds_none(
    client, db,
):
    hook = await _webhook(db)
    stamp = str(int(time.time()))
    accepted = await _post(client, hook, ALERT, stamp=stamp)
    assert accepted.status_code == 202, accepted.text
    [event] = await _events(db, hook)
    assert (event.type, event.verified, event.external, event.subject_kind) == (
        "alert.received", "hmac", True, "alert")
    assert event.project_id == await _workspace_of(db, hook)
    assert event.dedupe_key.startswith(f"webhook:{hook['id']}:")
    assert (event.data["title"], event.data["status"], event.data["severity"], event.data["source_system"]) == (
        "Disk full on db-1", "firing", "critical", "generic")
    assert event.data["webhook_event_id"] == accepted.json()["event_id"]
    assert await db.get(WebhookEvent, event.data["webhook_event_id"]) is not None
    assert "never-in-an-event" not in json.dumps(event.data) and "raw" not in event.data

    replayed = await _post(client, hook, ALERT, stamp=stamp)
    assert replayed.status_code == 409
    forged = await _post(client, hook, {**ALERT, "id": "A-2"}, secret="not-the-secret")
    assert forged.status_code == 401
    assert len(await _events(db, hook)) == 1


@pytest.mark.asyncio
async def test_a_signed_pull_request_opening_is_a_git_event_and_the_review_bot_still_queues(client, db, monkeypatch):
    from app.models.runtime.code_intelligence import CodeRepository

    hook = await _webhook(db, source_type="scm_pull_request")
    record = CodeRepository(project_id=await _workspace_of(db, hook), name="acme/pay", provider="github",
                            repo_root="/tmp/none", config_json={})
    store_settings(record, BotSettings("both"))
    db.add(record)
    await db.commit()
    spawned = []
    monkeypatch.setattr(bot_webhook, "_spawn", lambda coroutine: spawned.append(coroutine) or coroutine.close())
    payload = json.loads((FIXTURES / "github_pull_request_synchronize.json").read_text())
    payload["action"] = "opened"
    answered = await _post(client, hook, payload, headers={"X-GitHub-Event": "pull_request"})
    assert answered.status_code == 202, answered.text
    assert answered.json()["review_bot"] == {"outcome": "queued"} and len(spawned) == 1
    [event] = await _events(db, hook)
    assert (event.type, event.subject_kind, event.verified) == ("git.pull_request.opened", "pull_request", "hmac")
    assert (event.data["repository"], event.data["number"], event.data["provider"]) == ("acme/pay", "42", "github")
    assert event.data["branch"] == "feature/PAY-1-totals" and event.data["link"].endswith("/pull/42")

    payload["action"] = "synchronize"
    pushed = await _post(client, hook, payload, headers={"X-GitHub-Event": "pull_request"})
    assert pushed.status_code == 202, pushed.text
    assert sorted(item.type for item in await _events(db, hook)) == [
        "git.pull_request.opened", "git.pull_request.updated"]


@pytest.mark.asyncio
async def test_a_flow_bound_to_a_webhook_starts_once_through_the_dispatcher_never_directly(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    hook = await _webhook(db, project_id=workspace_id, task_id=flow["id"])
    listed = next(row for row in await admin_webhook_service.list_webhooks(db, viewer_id=(await db.execute(
        select(User.id).where(User.username == "admin"))).scalar_one()) if row["id"] == hook["id"])
    assert listed["state"] == "active", listed
    when = await client.put(f"{FLOWS}/{flow['id']}/when", headers=headers, json={"when": [
        {"type": "alert.received", "source": hook["id"], "filter": {"status": "firing"}}]})
    assert when.status_code == 200, when.text

    accepted = await _post(client, hook, ALERT)
    assert accepted.status_code == 202, accepted.text
    assert (accepted.json()["outcome"], accepted.json()["task_run_id"]) == ("started", None)
    assert await db.scalar(select(func.count()).select_from(TaskRun).where(TaskRun.task_id == flow["id"])) == 0

    assert await dispatch_pending(_factory(db), scheduler=scheduler) == 1
    assert await dispatch_pending(_factory(db), scheduler=scheduler) == 0
    [(task_id, started)] = scheduler.calls
    assert (task_id, started["trigger_type"]) == (flow["id"], "event")
    [event] = started["run_input"]["trigger"]["events"]
    assert (event["type"], event["source"], event["data"]["title"]) == (
        "alert.received", hook["id"], "Disk full on db-1")
    recorded = await db.get(WebhookEvent, accepted.json()["event_id"])
    await db.refresh(recorded)
    assert (recorded.task_run_id, recorded.parsed_message) == ("task-run-1", "The flow started")


async def _bound_flow(client, db, *, source_type="generic", bound=True, when=None):
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    hook = await _webhook(db, source_type=source_type, project_id=workspace_id, task_id=flow["id"] if bound else None)
    if when is not None:
        saved = await client.put(f"{FLOWS}/{flow['id']}/when", headers=headers, json={"when": [
            {**item, "source": hook["id"]} for item in when]})
        assert saved.status_code == 200, saved.text
    return flow, hook


@pytest.mark.asyncio
async def test_every_flow_start_from_a_webhooks_calls_counts_against_its_hourly_limit_and_is_announced(
    client, db, tickets, scheduler, monkeypatch,  # noqa: F811
):
    from app.services import outbound_webhook
    from tests.test_trigger_loops import _states

    announced = []

    async def emit(_db, **kwargs):
        announced.append(kwargs)
        return []

    monkeypatch.setattr(outbound_webhook, "emit_outbound_webhook_event", emit)
    flow, hook = await _bound_flow(client, db, bound=False, when=[{"type": "alert.received"}])
    (await db.get(Webhook, hook["id"])).rate_limit_per_hour = 1
    await db.commit()
    first = await _post(client, hook, ALERT)
    second = await _post(client, hook, {**ALERT, "id": "A-2", "title": "Disk full on db-2"})
    assert (first.status_code, second.status_code) == (202, 202)

    assert await dispatch_pending(_factory(db), scheduler=scheduler) == 2
    assert await _states(db, flow["id"]) == [
        ("started", None), ("refused", "its webhook reached the starts per hour it allows")]
    counted = await db.get(WebhookEvent, first.json()["event_id"])
    await db.refresh(counted)
    assert counted.task_run_id == "task-run-1"
    [sent] = announced
    assert (sent["event_type"], sent["payload"]["task_run_id"], sent["payload"]["alert"]["title"]) == (
        "alert.triggered", "task-run-1", "Disk full on db-1")


@pytest.mark.asyncio
async def test_a_bound_flows_quiet_window_start_is_written_back_to_the_webhooks_call(
    client, db, tickets, scheduler,  # noqa: F811
):
    from datetime import timedelta

    from app.models import TriggerDelivery

    flow, hook = await _bound_flow(client, db, when=[{"type": "alert.received", "quiet_minutes": 5}])
    accepted = await _post(client, hook, ALERT)
    assert accepted.status_code == 202, accepted.text
    await dispatch_pending(_factory(db), scheduler=scheduler)
    row = await db.get(WebhookEvent, accepted.json()["event_id"])
    await db.refresh(row)
    assert (row.status, row.parsed_message) == ("processing", "Waiting for the flow's quiet window")

    waiting = (await db.execute(select(TriggerDelivery).where(TriggerDelivery.task_id == flow["id"]))).scalar_one()
    waiting.created_at -= timedelta(minutes=10)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    await db.refresh(row)
    assert (row.status, row.task_run_id, row.parsed_message) == ("processed", "task-run-1", "The flow started")


@pytest.mark.asyncio
async def test_a_signed_call_a_flow_cannot_read_says_so(client, db, tickets):  # noqa: F811
    _flow, hook = await _bound_flow(client, db, source_type="jira_change")
    (await db.get(Webhook, hook["id"])).alert_filter = "all"
    await db.commit()
    answered = await _post(client, hook, {"summary": "No issue key"})
    assert answered.status_code == 202, answered.text
    assert (answered.json()["outcome"], answered.json()["message"]) == (
        "skipped", "The signed call carries nothing a flow can start on: nothing started")
