"""The host takes the plugin event contract from the SDK: same refusals, same limits, and no two event ids cut to one."""

from __future__ import annotations

import octryx_plugins.events as contract
import pytest
from sqlalchemy import func, select

from app.models import PluginInstall
from app.models.runtime.trigger import TriggerEvent
from app.services.flows import trigger_outbox
from app.services.plugins import events_intake
from app.services.plugins.manifest_parse import parse_manifest
from tests.policy_engine_support import bearer
from tests.test_plugin_events import EVENTS, MANIFEST, _event, _mail_workspace, _signed


def _install() -> PluginInstall:
    return PluginInstall(id="install-1", plugin_key="acme.mail", workspace_id="ws-1",
                         manifest_json=parse_manifest(MANIFEST.decode()).as_dict())


def test_the_host_uses_the_sdk_contract_and_its_limits_match_the_outbox():
    assert events_intake.PluginEventRefusedError is contract.PluginEventRefusedError
    assert events_intake.MAX_BODY_BYTES == contract.MAX_BODY_BYTES
    assert events_intake.ITEM_FIELDS == contract.ITEM_FIELDS
    assert contract.MAX_DATA_BYTES == trigger_outbox.MAX_DATA_BYTES
    assert set(contract.ITEM_FIELDS) == set(trigger_outbox.ITEM_FIELDS) - {"previous", "raw", "truncated"}


def test_the_stored_time_is_naive_utc():
    event = events_intake.trigger_event(_install(), _event(occurred_at="2026-11-30T09:00:00+01:00"))
    assert event["occurred_at"].isoformat() == "2026-11-30T08:00:00"


def test_an_overlong_event_id_is_refused_and_the_longest_one_fits_the_dedupe_key():
    longest = "x" * 200
    assert events_intake.trigger_event(_install(), _event(id=longest))["dedupe_key"] == f"plugin:install-1:{longest}"
    with pytest.raises(events_intake.PluginEventRefusedError) as refused:
        events_intake.trigger_event(_install(), _event(id=longest + "a"))
    assert (refused.value.status, refused.value.code) == (422, "event_invalid")


@pytest.mark.asyncio
async def test_ids_that_differ_only_past_the_limit_are_refused_not_answered_as_duplicates(client, db, tmp_path):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]

    async def push(**event):
        raw, headers = _signed(secret, _event(**event))
        return await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)

    longest = "x" * 200
    assert (await push(id=longest)).json()["duplicate"] is False
    assert (await push(id=longest)).json() == {"event_id": None, "duplicate": True}
    for event_id in (longest + "a", longest + "b"):
        answer = await push(id=event_id)
        assert (answer.status_code, answer.json()["detail"]["code"]) == (422, "event_invalid")
        # Of a type the plugin does not declare it is no retry of the shorter id either.
        unknown = await push(id=event_id, type="mail.never")
        assert (unknown.status_code, unknown.json()["detail"]["code"]) == (422, "trigger_type_unknown")
    stored = await db.scalar(select(func.count()).select_from(TriggerEvent).where(
        TriggerEvent.project_id == workspace_id))
    assert stored == 1
