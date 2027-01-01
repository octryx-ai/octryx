"""A stored webhook whose provider was removed keeps its record; its calls are recorded, never read or routed."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.models.integration.webhook import Webhook, WebhookEvent
from app.services.inbound_alerts import source_gate, trigger
from app.services.inbound_alerts.views import serialize_webhook
from app.services.secure_work.intake.registry import sync_task_types
from tests.s5_alert_dedup_support import A, QueueOnly, am, deliver, task_runs
from tests.test_inbound_alert_starts_action import _post, _setup

PULL = {"action": "closed", "repository": {"full_name": "shop/checkout"},
        "pull_request": {"number": 7, "merged": True, "title": "Fix", "head": {"ref": "fix", "sha": "a" * 40},
                         "base": {"ref": "main"}, "html_url": "https://scm.example.test/shop/checkout/pull/7"}}
HEADERS = {"X-GitHub-Event": "pull_request"}


def _never(*args, **kwargs):
    raise AssertionError("an absent provider's call must not get here")


async def test_an_absent_source_is_recorded_and_starts_nothing(db, monkeypatch):
    _admin, _project, task, created = await _setup(db)
    kept = await deliver(db, created["id"], am(A))
    assert kept["outcome"] == "started"
    runs = await task_runs(db, task.id)

    monkeypatch.setattr(source_gate, "SOURCE_TYPES", ("generic",))
    monkeypatch.setattr(trigger, "normalize_alert", _never)
    monkeypatch.setattr(trigger, "_notify_watches", _never)
    monkeypatch.setattr("app.services.flows.trigger_webhooks.emit_webhook_event", _never)
    scheduler = QueueOnly(db)
    result = await deliver(db, created["id"], am(("fp-new", "2026-10-15T11:00:00Z")), scheduler)

    assert (result["accepted"], result["outcome"], result["reason"]) == (False, "needs_setup", "source_unavailable")
    assert scheduler.runs == [] and await task_runs(db, task.id) == runs
    event = await db.get(WebhookEvent, result["event_id"])
    assert event.raw_payload["alerts"][0]["fingerprint"] == "fp-new", "the call itself is kept"
    assert (event.fingerprint, event.alert_title) == (None, None), "but it is not read"
    assert (await db.get(WebhookEvent, kept["event_id"])).outcome == "started", "history stays as it was"

    shown = await serialize_webhook(db, await db.get(Webhook, created["id"]))
    assert (shown["state"], shown["setup_gap"]) == ("needs_setup", "source_unavailable")
    assert shown["setup_message"] == "The source of this webhook is not installed."


async def test_an_absent_source_still_refuses_a_forged_call_first(client, db, monkeypatch):
    _admin, _project, _task, created = await _setup(db)
    monkeypatch.setattr(source_gate, "SOURCE_TYPES", ("generic",))
    forged = await _post(client, created["id"], am(A), "not-the-secret")
    assert forged.status_code == 401
    signed = await _post(client, created["id"], am(A), created["secret"])
    assert signed.json()["reason"] == "source_unavailable"


@pytest.mark.parametrize("source_type", ["scm_pull_request", "ci_build"])
async def test_a_run_event_of_an_absent_provider_moves_nothing(db, monkeypatch, source_type):
    _admin, _project, _task, created = await _setup(db)
    webhook = await db.get(Webhook, created["id"])
    webhook.source_type, webhook.accept_untimestamped = source_type, True
    await db.commit()
    without = {key: alerts for key, alerts in source_gate.PROVIDER_ALERTS.items() if key != "github"}
    monkeypatch.setattr(source_gate, "PROVIDER_ALERTS", without)
    for target in ("app.services.flows.trigger_webhooks.emit_webhook_event",
                   "app.services.workflow_runs.watch.deliver_event",
                   "app.services.pr_review_bot.webhook.on_scm_webhook"):
        monkeypatch.setattr(target, _never)

    result = await trigger.receive_alert(
        db, webhook=webhook, body=json.dumps(PULL).encode(),
        headers={**HEADERS, "X-Webhook-Secret": created["secret"]}, intake_task_types=sync_task_types)

    assert (result["outcome"], result["workflow_runs"]) == ("run_event", [])
    assert result["message"] == "Not an event workflow runs watch" and "review_bot" not in result
    stored = (await db.execute(select(WebhookEvent).where(WebhookEvent.id == result["event_id"]))).scalar_one()
    assert stored.raw_payload["pull_request"]["number"] == 7


def test_a_mixed_envelope_never_reaches_the_absent_providers_reader(monkeypatch):
    without = {key: alerts for key, alerts in source_gate.PROVIDER_ALERTS.items() if key != "github"}
    mixed = {**PULL, "object_kind": "merge_request"}
    assert source_gate.sent_by_installed_provider("scm_pull_request", PULL, HEADERS)
    monkeypatch.setattr(source_gate, "PROVIDER_ALERTS", without)
    assert not source_gate.sent_by_installed_provider("scm_pull_request", PULL, HEADERS)
    assert not source_gate.sent_by_installed_provider("scm_pull_request", mixed, HEADERS)
