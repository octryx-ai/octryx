"""A server phase turn lost between its claim and its dispatch starts again exactly once, never beside another turn."""

import ast
import asyncio
from pathlib import Path

import pytest
from sqlalchemy import event

from app.db import core as db_core
from app.models import Project
from app.services.agent_gateway.engine_policy import set_person_choice
from app.services.devices import agent_runtime
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.session import message_dispatch
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.server_dispatch import dispatch_marked
from app.services.workflow_runs.server_recovery import recover_pending_turns
from tests.devices.test_agent_runtime_pool import _runner, _runners_on  # noqa: F401
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.test_workflow_turn_ownership import _pending_server_run
from tests.workflow_run_octryx_continuation_support import _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("own_sessions")]


@pytest.fixture
def scheduled(monkeypatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(server, "schedule_continuation", calls.append)
    return calls


@pytest.fixture
async def pending(client, db, monkeypatch):
    runner, _ = await _runner(client, db)
    runner.engines = ["codex"]
    admin, _, thread, run = await _pending_server_run(db)
    await set_person_choice(db, user_id=admin.id, engine="codex", workspace_id=thread.project_id)
    await db.commit()

    async def ended(*_args):
        return "done"

    monkeypatch.setattr(agent_runtime, "_wait", ended)
    return admin, thread, run


def _state(run) -> dict:
    return run.context[server.CONTEXT_KEY]


async def _lose_process(db, thread, run) -> None:
    async def killed(*_args, **_kwargs):
        raise asyncio.CancelledError

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(message_dispatch, "send_session_message", killed)
        with pytest.raises(asyncio.CancelledError):
            await server.start_pending_turn(thread.id)
    await db.refresh(run)
    assert _state(run)["state"] == server.STATE_STARTED


async def _start(db, thread, run) -> None:
    await server.start_pending_turn(thread.id)
    await db.refresh(run)
    await db.refresh(thread)


async def test_a_turn_lost_before_dispatch_starts_once_after_two_sweeps(db, pending, scheduled):
    _, thread, run = pending
    await _lose_process(db, thread, run)
    assert await recover_pending_turns(db) == [run.id]
    assert _state(run)["state"] == server.STATE_PENDING
    await recover_pending_turns(db)
    assert set(scheduled) == {thread.id}
    for _ in range(2):
        await _start(db, thread, run)
    assert len(await _jobs(db, thread)) == 1
    assert await recover_pending_turns(db) == []


async def test_a_claim_of_a_live_replica_is_left_alone(db, pending, scheduled):
    _, thread, run = pending
    await renew_process_lease(db)
    await _lose_process(db, thread, run)
    assert await recover_pending_turns(db) == [] and scheduled == []
    assert _state(run)["state"] == server.STATE_STARTED


async def test_a_turn_lost_after_dispatch_is_not_sent_again(db, pending, scheduled, monkeypatch):
    _, thread, run = pending

    async def killed(*_args):
        raise asyncio.CancelledError

    monkeypatch.setattr(agent_runtime, "_wait", killed)
    with pytest.raises(asyncio.CancelledError):
        await server.start_pending_turn(thread.id)
    await db.refresh(run)
    await db.refresh(thread)
    [job] = await _jobs(db, thread)
    assert _state(run)["dispatched"] is True
    # Even with the job over and no target on the thread, the committed dispatch is the evidence.
    job.status = "idle"
    thread.metadata_ = {key: value for key, value in thread.metadata_.items() if key != "execution_target"}
    await db.commit()
    assert await recover_pending_turns(db) == [] and scheduled == []


@pytest.mark.parametrize("change", ["stopped", "taken_over", "next_pass"])
async def test_a_late_dispatch_commits_nothing_once_its_claim_is_gone(db, pending, monkeypatch, change):
    _, thread, run = pending
    real = message_dispatch.send_session_message

    async def late(*args, **kwargs):
        async with db_core.async_session_factory() as other:
            current = await other.get(type(run), run.id)
            if change == "stopped":
                current.status = "stopped"
            elif change == "taken_over":
                current.context = {**current.context, server.CONTEXT_KEY: {**_state(current), "token": "other"}}
            else:
                current.node_state = {**current.node_state, "entry": 3}
            current.state_version += 1
            await other.commit()
        return await real(*args, **kwargs)

    monkeypatch.setattr(message_dispatch, "send_session_message", late)
    await _start(db, thread, run)
    assert await _jobs(db, thread) == []
    assert run.status == ("stopped" if change == "stopped" else "running")
    assert "dispatched" not in _state(run)


@pytest.mark.parametrize("case", ["owner_disabled", "workspace_disabled", "stopped", "next_pass", "legacy"])
async def test_a_lost_claim_is_not_restarted_without_authority_or_proof(db, pending, scheduled, case):
    admin, thread, run = pending
    await _lose_process(db, thread, run)
    if case == "owner_disabled":
        admin.is_active = False
    elif case == "workspace_disabled":
        (await db.get(Project, thread.project_id)).is_active = False
    elif case == "stopped":
        run.status = "stopped"
    elif case == "next_pass":
        run.node_state = {**run.node_state, "entry": 3}
    else:  # claimed by a version that recorded neither its process nor its dispatch
        run.context = {**run.context, server.CONTEXT_KEY: {"node_id": "work", "entry": 2, "state": "started"}}
    await db.commit()
    assert await recover_pending_turns(db) == [] and scheduled == []
    assert _state(run)["state"] == server.STATE_STARTED


async def test_a_turn_that_keeps_losing_its_process_pauses_the_run(db, pending, scheduled):
    _, thread, run = pending
    for _ in range(3):
        assert _state(run)["state"] == server.STATE_PENDING
        await _lose_process(db, thread, run)
        await recover_pending_turns(db)
    assert run.status == "paused" and server.CONTEXT_KEY not in run.context
    assert run.node_state["pause"]["code"] == "server_turn_refused_interrupted"
    assert run.node_state["pause"]["resume"] == {"kind": "restart", "node_id": "work"}
    assert len(scheduled) == 2


async def test_a_dispatch_error_in_a_live_process_pauses_instead_of_staying_started(db, pending, monkeypatch):
    _, thread, run = pending

    async def broken(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(message_dispatch, "send_session_message", broken)
    await _start(db, thread, run)
    assert run.status == "paused"
    assert run.node_state["pause"]["code"] == "server_turn_refused_dispatch_failed"


async def test_an_error_after_dispatch_leaves_the_running_turn_alone(db, pending, monkeypatch):
    _, thread, run = pending

    async def broken(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(agent_runtime, "_wait", broken)
    await _start(db, thread, run)
    assert run.status == "running" and _state(run)["dispatched"] is True
    assert len(await _jobs(db, thread)) == 1


async def _claimed_flush(db, thread, run, change) -> None:
    [job] = await _jobs(db, thread)
    marker = {key: value for key, value in _state(run).items() if key != "dispatched"}
    run.context = {**run.context, server.CONTEXT_KEY: marker}
    job.status = "idle"
    await db.commit()
    with dispatch_marked(db, key=server.CONTEXT_KEY, run_id=run.id, session_id=thread.id, token=marker["token"]):
        job.status = "running"
        change()
        await db.flush()


async def test_the_mark_survives_changes_of_the_run_in_its_own_and_later_flushes(db, pending):
    _, thread, run = pending
    await _start(db, thread, run)

    def note(name):
        run.context = {**run.context, name: True}

    await _claimed_flush(db, thread, run, lambda: note("same_flush"))
    note("later_flush")
    await db.flush()
    await db.refresh(run)
    assert _state(run)["dispatched"] is True
    assert run.context["same_flush"] is True and run.context["later_flush"] is True


async def test_the_mark_is_kept_when_the_run_changes_only_after_it(db, pending):
    _, thread, run = pending
    await _start(db, thread, run)
    await _claimed_flush(db, thread, run, lambda: None)
    run.context = {**run.context, "later_flush": True}
    await db.flush()
    await db.refresh(run)
    assert _state(run)["dispatched"] is True and run.context["later_flush"] is True


async def test_the_mark_reads_and_writes_the_run_through_the_viewer_filtered_session(db, pending):
    _, thread, run = pending
    await _start(db, thread, run)
    seen: list[str] = []

    def record(state) -> None:
        if type(run) in {mapper.class_ for mapper in state.all_mappers}:
            seen.append("update" if state.is_update else "select")

    def observe() -> None:
        event.listen(db.sync_session, "do_orm_execute", record)

    try:
        await _claimed_flush(db, thread, run, observe)
    finally:
        event.remove(db.sync_session, "do_orm_execute", record)
    assert seen == ["select", "update"]


async def test_workflow_runs_ask_the_session_layer_who_owns_a_turn():
    # runtime_ownership settles workflow runs, so an import back would close a package cycle.
    package = Path(server.__file__).parent
    importers = [path.name for path in package.rglob("*.py") for node in ast.walk(ast.parse(path.read_text("utf-8")))
                 if isinstance(node, ast.ImportFrom) and "runtime_ownership" in (node.module or "").split(".")]
    assert importers == []
