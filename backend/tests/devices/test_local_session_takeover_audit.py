"""A refused takeover stays on record without revealing the user’s folder to other readers."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.models import (
    DeviceJob,
    LocalClaudeSession,
    PolicyDecisionLog,
    Project,
    SafeModeState,
    Session,
    SystemConfig,
    User,
)
from app.services.data_access.viewer import as_viewer
from app.services.decisions.flusher import flush_allow_counts
from app.services.decisions.recorder import take_allow_counts
from app.services.decisions.timeline import list_decisions
from app.services.devices.hub import device_hub
from app.services.devices.local_sessions import LocalSessionError, apply_report, take_over
from app.services.devices.platform_switch import set_device_runs_platform_enabled
from app.services.policy_evaluation.decision_log import clear_decision_buffer, flush_decision_log
from tests.conftest import shared_test_session_factory
from tests.devices.test_local_sessions import _mac, _report, _web

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]
FOLDER = "/Users/dev/projects"


@pytest.fixture(autouse=True)
def _clean_buffers(monkeypatch):
    clear_decision_buffer()
    take_allow_counts()
    monkeypatch.setattr(device_hub, "reachable", lambda _device: True)
    yield
    clear_decision_buffer()
    take_allow_counts()


async def _reported(db):
    user, device = await _mac(db, f"audit-{uuid.uuid4().hex[:6]}")
    await apply_report(db, device, _report())
    await db.commit()
    local_id = (await db.execute(select(LocalClaudeSession.id).where(
        LocalClaudeSession.device_id == device.id))).scalar_one()
    await db.commit()
    return user, local_id


async def _switch(db, user, *, enabled):
    await set_device_runs_platform_enabled(db, enabled=enabled, actor_id=user.id)
    await db.commit()


async def _hold(db):
    db.add(SafeModeState(project_id=None, state="active", reason="ticket storm"))
    await db.commit()


async def _send(client, user, local_id):
    return await client.post(f"/api/v1/mobile/local-sessions/{local_id}/messages", json={"message": "Go on"},
                             headers=_web(user))


async def _stored():
    await flush_decision_log(prune=False)
    async with shared_test_session_factory() as session:
        return list((await session.execute(select(PolicyDecisionLog).where(
            PolicyDecisionLog.gate == "device_job"))).scalars())


async def _seen_by(user_id):
    async with shared_test_session_factory() as session:
        with as_viewer(user_id):
            return (await list_decisions(session, gate="device_job"))["items"]


async def _admin_id():
    async with shared_test_session_factory() as session:
        return (await session.execute(select(User.id).where(User.username == "admin"))).scalar_one()


async def _private_count(user_id):
    async with shared_test_session_factory() as session:
        return (await session.execute(select(func.count()).select_from(Project).where(
            Project.access_mode == "private", Project.owner_user_id == user_id))).scalar_one()


@pytest.mark.parametrize("refusal", ["device_runs_platform_disabled", "emergency_stop"])
async def test_a_refused_first_take_over_is_recorded_without_the_folder(client, db, refusal):
    user, local_id = await _reported(db)
    if refusal == "emergency_stop":
        await _hold(db)
    else:
        await _switch(db, user, enabled=False)
    refused = await _send(client, user, local_id)
    assert refused.json()["reason"] == refusal, refused.text
    assert await _private_count(user.id) == 0

    [record] = await _stored()
    assert (record.outcome, record.reason, record.principal) == ("denied", refusal, user.id)
    assert (record.workspace_id, record.session_id) == (None, None)
    [seen] = await _seen_by(await _admin_id())
    assert seen["id"] == record.id and seen["reason"] == refusal
    assert FOLDER not in str(seen)
    assert take_allow_counts() == []


@pytest.mark.parametrize("refusal", ["device_runs_platform_disabled", "emergency_stop", "device_job_busy"])
async def test_a_refusal_in_a_stored_private_workspace_keeps_the_folder_for_the_owner_only(client, db, refusal):
    user, local_id = await _reported(db)
    started = await _send(client, user, local_id)
    assert started.status_code == 201, started.text
    [(_hour, gate, _action, workspace_id, count)] = take_allow_counts()
    assert (gate, workspace_id, count) == ("device_job", started.json()["workspace_id"], 1)
    if refusal == "device_runs_platform_disabled":
        await _switch(db, user, enabled=False)
    elif refusal == "emergency_stop":
        await _hold(db)
    refused = await _send(client, user, local_id)
    assert refused.json()["reason"] == refusal, refused.text

    [record] = await _stored()
    assert (record.workspace_id, record.session_id) == (workspace_id, started.json()["thread_id"])
    [own] = await _seen_by(user.id)
    assert FOLDER in own["what_code"] and own["reason"] == refusal
    assert await _seen_by(await _admin_id()) == []
    assert take_allow_counts() == []


async def test_a_new_thread_lost_with_the_refusal_is_not_named_in_the_record(client, db):
    user, local_id = await _reported(db)
    started = (await _send(client, user, local_id)).json()
    row = await db.get(LocalClaudeSession, local_id, populate_existing=True)
    row.thread_session_id = None
    await db.commit()
    await _hold(db)
    assert (await _send(client, user, local_id)).status_code == 409
    [record] = await _stored()
    assert (record.workspace_id, record.session_id) == (started["workspace_id"], None)


@pytest.mark.parametrize("fork", [False, True])
async def test_a_refusal_leaves_the_callers_transaction_open(client, db, fork):
    user, local_id = await _reported(db)
    await _hold(db)
    async with shared_test_session_factory() as caller:
        caller.add(SystemConfig(key="test.callers.own.write", value="pending"))
        await caller.flush()
        owner = await caller.get(User, user.id)
        with pytest.raises(LocalSessionError, match="emergency_stop"):
            await take_over(caller, user=owner, local_id=local_id, prompt="Go on", fork=fork)
        async with shared_test_session_factory() as other:
            assert await other.get(SystemConfig, "test.callers.own.write") is None
        assert await caller.get(SystemConfig, "test.callers.own.write") is not None
        await caller.rollback()
    [record] = await _stored()  # the caller's rollback takes nothing from the decision log
    assert record.reason == "emergency_stop" and FOLDER not in record.resource
    async with shared_test_session_factory() as other:
        assert await other.get(SystemConfig, "test.callers.own.write") is None
        for model in (DeviceJob, Session):
            assert (await other.execute(select(func.count()).select_from(model).where(
                (model.owner_user_id if model is DeviceJob else model.user_id) == user.id))).scalar_one() == 0


async def test_an_unexpected_failure_counts_no_allowed_run(client, db, monkeypatch):
    from app.services.devices import jobs

    async def broken(*_args, **_kwargs):
        raise RuntimeError("database gone")

    monkeypatch.setattr(jobs, "start_turn", broken)
    user, local_id = await _reported(db)
    async with shared_test_session_factory() as caller:
        owner = await caller.get(User, user.id)
        with pytest.raises(RuntimeError, match="database gone"):
            await take_over(caller, user=owner, local_id=local_id, prompt="Go on")
        await caller.rollback()
    assert await flush_allow_counts() == 0
