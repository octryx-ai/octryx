"""A server turn is claimed only with current rights and sent only on the definition it was claimed with."""

import pytest
from sqlalchemy import delete, select, update

from app.db import core as db_core
from app.models import FlowDefinitionVersion, Message, Project, User, UserProject, UserRole, WorkflowRun
from app.services.session import message_dispatch
from app.services.session_contracts.turn_refusals import TurnRefusal, TurnRefusalState
from app.services.workflow_runs import records
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.canvas_layout import LAYOUT_KEY
from app.services.workflow_runs.definition_pin import PIN_KEY
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.server_recovery import recover_pending_turns
from tests.devices.test_agent_runtime_pool import _runners_on  # noqa: F401
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.test_workflow_server_dispatch_recovery import _start, _state, pending, scheduled  # noqa: F401
from tests.workflow_run_octryx_continuation_support import _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("own_sessions")]


async def _revoke(session, case: str, user_id: str, project_id: str) -> None:
    unsynced = {"synchronize_session": False}
    if case == "user_disabled":
        await session.execute(update(User).where(User.id == user_id).values(is_active=False), execution_options=unsynced)
    elif case == "workspace_disabled":
        await session.execute(update(Project).where(Project.id == project_id).values(is_active=False),
                              execution_options=unsynced)
    else:
        for grant in (UserRole, UserProject):
            await session.execute(delete(grant).where(grant.user_id == user_id), execution_options=unsynced)


async def _change(run_id: str, change: str) -> None:
    async with db_core.async_session_factory() as other:
        version_id = (await other.get(WorkflowRun, run_id)).flow_definition_version_id
        if change == "missing":
            await other.execute(update(WorkflowRun).where(WorkflowRun.id == run_id)
                                .values(flow_definition_version_id=None))
        else:
            version = await other.get(FlowDefinitionVersion, version_id)
            stored = dict(version.definition_json)
            if change == "layout":
                version.definition_json = {**stored, LAYOUT_KEY: {"positions": {"work": {"x": 1, "y": 2}}}}
            else:
                version.definition_json = {**stored, "nodes": [
                    {**node, "label": "Altered"} if node["id"] == "work" else node for node in stored["nodes"]]}
        await other.commit()


def _before_send(monkeypatch, action) -> None:
    real = message_dispatch.send_session_message

    async def late(*args, **kwargs):
        await action()
        return await real(*args, **kwargs)

    monkeypatch.setattr(message_dispatch, "send_session_message", late)


async def _assert_nothing_sent(db, thread) -> None:
    assert await _jobs(db, thread) == [] and thread.status != "running"
    assert (await db.execute(select(Message.id).where(Message.session_id == thread.id))).first() is None


@pytest.mark.parametrize("moment", ["before_claim", "while_locking"])
@pytest.mark.parametrize("case", ["user_disabled", "workspace_disabled", "access_removed"])
async def test_a_turn_without_current_rights_is_not_claimed(db, pending, scheduled, monkeypatch, case, moment):  # noqa: F811
    admin, thread, run = pending
    sent: list[str] = []

    async def send(_db, *, session_id, **_kwargs):
        sent.append(session_id)

    monkeypatch.setattr(message_dispatch, "send_session_message", send)
    if moment == "before_claim":
        await _revoke(db, case, admin.id, thread.project_id)
        await db.commit()
    else:
        real = records.lock_run

        async def locked(session, current):
            # Loaded copies from before the lock must not count as today's rights.
            await session.get(User, admin.id)
            await session.get(Project, thread.project_id)
            await _revoke(session, case, admin.id, thread.project_id)
            return await real(session, current)

        monkeypatch.setattr(records, "lock_run", locked)
    await _start(db, thread, run)
    assert sent == [] and run.status == "paused" and server.CONTEXT_KEY not in run.context
    assert run.node_state["pause"]["code"] == "server_turn_refused_access_revoked"
    assert await recover_pending_turns(db) == [] and scheduled == []


@pytest.mark.parametrize("change", ["altered", "missing"])
async def test_a_definition_changed_after_the_claim_is_not_dispatched(db, pending, scheduled, monkeypatch, change):  # noqa: F811
    _, thread, run = pending
    _before_send(monkeypatch, lambda: _change(run.id, change))
    await _start(db, thread, run)
    await _assert_nothing_sent(db, thread)
    assert (run.status, run.pause_reason) == ("paused", "needs_configuration")
    assert run.node_state["pause"]["code"] == ("definition_changed" if change == "altered" else "definition_missing")
    assert server.CONTEXT_KEY not in run.context
    assert await recover_pending_turns(db) == [] and scheduled == []


async def test_a_run_without_a_recorded_digest_is_bound_by_its_claim(db, pending, monkeypatch):  # noqa: F811
    _, thread, run = pending
    run.context = {key: value for key, value in run.context.items() if key != PIN_KEY}
    await db.commit()
    _before_send(monkeypatch, lambda: _change(run.id, "altered"))
    await _start(db, thread, run)
    await _assert_nothing_sent(db, thread)
    assert run.status == "paused" and server.CONTEXT_KEY not in run.context
    assert run.node_state["pause"]["code"] == "server_turn_refused_definition_changed"


async def test_a_definition_changed_during_the_model_fallback_is_not_dispatched(db, pending, monkeypatch):  # noqa: F811
    _, thread, run = pending
    real, targets = message_dispatch.send_session_message, []

    async def refuse_first(*args, runtime_target_id=None, **kwargs):
        targets.append(runtime_target_id)
        if runtime_target_id:
            await _change(run.id, "altered")
            return TurnRefusal(TurnRefusalState.RUNTIME_NOT_ALLOWED, "not allowed")
        return await real(*args, runtime_target_id=runtime_target_id, **kwargs)

    async def target(*_args):
        return "phase-model"

    monkeypatch.setattr(message_dispatch, "send_session_message", refuse_first)
    monkeypatch.setattr(server, "phase_runtime_target_id", target)
    await _start(db, thread, run)
    assert targets == ["phase-model", None]
    await _assert_nothing_sent(db, thread)
    assert run.node_state["pause"]["code"] == "definition_changed" and server.CONTEXT_KEY not in run.context


async def test_a_moved_canvas_box_does_not_hold_the_turn(db, pending, monkeypatch):  # noqa: F811
    _, thread, run = pending
    _before_send(monkeypatch, lambda: _change(run.id, "layout"))
    await _start(db, thread, run)
    assert run.status == "running" and _state(run)["dispatched"] is True
    assert len(await _jobs(db, thread)) == 1


async def test_a_replaced_claim_on_a_changed_definition_leaves_the_new_claim_alone(db, pending, monkeypatch):  # noqa: F811
    _, thread, run = pending

    async def taken_over():
        await _change(run.id, "altered")
        async with db_core.async_session_factory() as other:
            current = await other.get(WorkflowRun, run.id)
            current.context = {**current.context, server.CONTEXT_KEY: {**_state(current), "token": "other"}}
            current.state_version += 1
            await other.commit()

    _before_send(monkeypatch, taken_over)
    await _start(db, thread, run)
    await _assert_nothing_sent(db, thread)
    assert run.status == "running" and _state(run)["token"] == "other"


async def test_a_held_turn_is_sent_once_after_its_definition_is_restored(db, pending, scheduled, monkeypatch):  # noqa: F811
    admin, thread, run = pending
    version = await db.get(FlowDefinitionVersion, run.flow_definition_version_id)
    original = dict(version.definition_json)
    with monkeypatch.context() as patch:
        _before_send(patch, lambda: _change(run.id, "altered"))
        await _start(db, thread, run)
    assert run.status == "paused"
    await db.refresh(version)
    version.definition_json = original
    await db.commit()
    await continue_run(db, run, user=admin, k=1, is_admin=True)
    await db.commit()
    for _ in range(2):
        await _start(db, thread, run)
    assert run.status == "running" and len(await _jobs(db, thread)) == 1
