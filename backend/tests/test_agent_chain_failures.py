"""Partial history, cancellation and retries at the agent dispatch boundary."""

import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import AgentChainRun, DeviceJob, Project, Session, User
from app.services.agent_chain import execute_agent_chain, execution, runs, templates
from tests.scripted_pool_support import POOL_FOLDER, RUNNER_ID, _runner_device

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


async def _args(db, names):
    project = await db.scalar(select(Project).where(Project.name == "acme-orders"))
    user = await db.scalar(select(User).where(User.username == "admin"))
    template = await templates.create_agent_chain_template(db, current_user=user, payload={
        "name": "Branch failure", "project_id": project.id,
        "steps": [{"id": name, "name": name, "agent_type": "diagnosis", "input_mapping": {"template": name},
                   "parallel_group": "group", "execution_mode": "parallel"} for name in names],
    })
    return dict(template_id=template["id"], current_user=user,
                session_factory=async_sessionmaker(db.bind, expire_on_commit=False))


async def _read(factory, template_id):
    async with factory() as db:
        return (await db.scalars(select(AgentChainRun).where(AgentChainRun.template_id == template_id))).one()


@pytest.mark.parametrize("cleanup_fails", [False, True])
async def test_failure_waits_for_sibling_cleanup_and_keeps_history(db, monkeypatch, cleanup_fails):
    args = await _args(db, ["done", "slow", "broken"])
    ready, cleanup, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    finished = asyncio.Event()
    original = execution._branch

    async def observe(*args):
        await original(*args)
        finished.set()

    monkeypatch.setattr(execution, "_branch", observe)

    async def agent(*, user_message, **kwargs):
        if user_message == "done":
            yield SimpleNamespace(role="assistant", content="kept")
        elif user_message == "slow":
            ready.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cleanup.set()
                await release.wait()
                if cleanup_fails:
                    raise RuntimeError("private detail") from None
                raise
        else:
            await ready.wait()
            await finished.wait()
            raise ValueError("private detail")

    chain = asyncio.create_task(execute_agent_chain(db, **args, run_agent_fn=agent))
    try:
        await asyncio.wait_for(cleanup.wait(), 2)
        assert not chain.done()
        run = await _read(args["session_factory"], args["template_id"])
        assert run.status == "running" and run.completed_at is None
    finally:
        release.set()
        with pytest.raises(ValueError):
            await chain
    run = await _read(args["session_factory"], args["template_id"])
    assert run.status == "failed" and run.completed_at
    expected = "failed" if cleanup_fails else "cancelled"
    assert [item["status"] for item in run.step_results] == ["completed", expected, "failed"]
    assert run.step_results[2]["error_type"] == "ValueError"
    if cleanup_fails:
        assert run.step_results[1]["error_type"] == "RuntimeError"
    assert run.step_results[0]["content"] == "kept"
    assert "private detail" not in str(run.step_results) + run.error
    assert len({item["session_id"] for item in run.step_results}) == 3


@pytest.mark.parametrize("parallel", [False, True])
async def test_lock_after_dispatch_never_repeats_action(db, parallel):
    args = await _args(db, ["write"])
    factory = args["session_factory"]
    if not parallel:
        args["session_factory"] = None
    actions = []

    async def agent(*, session_id, **kwargs):
        actions.append(session_id)
        if len(actions) == 1:
            raise OperationalError("write", {}, Exception("database is locked"))
        yield SimpleNamespace(role="assistant", content="duplicate")

    with pytest.raises(OperationalError):
        await execute_agent_chain(db, **args, run_agent_fn=agent)
    assert len(actions) == 1
    run = await _read(factory, args["template_id"])
    assert run.status == "failed"
    assert run.step_results[0]["session_id"] == actions[0]
    assert run.step_results[0]["status"] == "unknown"


async def test_caller_cancel_drains_all_branches(db):
    args = await _args(db, ["one", "two"])
    entered, stopped = set(), set()
    ready = asyncio.Event()

    async def agent(*, user_message, **kwargs):
        entered.add(user_message)
        if len(entered) == 2:
            ready.set()
        try:
            await asyncio.Event().wait()
            yield
        finally:
            stopped.add(user_message)

    chain = asyncio.create_task(execute_agent_chain(db, **args, run_agent_fn=agent))
    await asyncio.wait_for(ready.wait(), 3)
    chain.cancel()
    with pytest.raises(asyncio.CancelledError):
        await chain
    assert stopped == {"one", "two"}
    run = await _read(args["session_factory"], args["template_id"])
    assert run.status == "cancelled" and run.completed_at
    assert [item["status"] for item in run.step_results] == ["cancelled", "cancelled"]


async def test_same_request_deduplicates_in_flight_and_after_failure(db):
    args = await _args(db, ["write"])
    ready, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def agent(*, session_id, **kwargs):
        calls.append(session_id)
        ready.set()
        await release.wait()
        raise ValueError("failed after dispatch")
        yield

    args.update(run_agent_fn=agent, idempotency_key="test-request")
    first = asyncio.create_task(execute_agent_chain(db, **args))
    try:
        await asyncio.wait_for(ready.wait(), 3)
        async with args["session_factory"]() as other:
            repeat = await asyncio.wait_for(execute_agent_chain(other, **args), 2)
            assert repeat["status"] == "running"
    finally:
        release.set()
        with pytest.raises(ValueError):
            await first
    final = await execute_agent_chain(db, **args)
    assert final["id"] == repeat["id"] and final["status"] == "failed"
    assert len(calls) == 1
    with pytest.raises(HTTPException) as conflict:
        await execute_agent_chain(db, **args, input_payload={"different": True})
    assert conflict.value.status_code == 409
    session = await db.get(Session, calls[0])
    assert session.metadata_["agent_chain_run_id"] == final["id"]


@pytest.mark.parametrize("late", [False, True])
async def test_device_stop_waits_for_acknowledgement(db, monkeypatch, late):
    from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
    from app.services.runtime_ownership.settlement import TRIGGER_SWEEP

    if late:
        monkeypatch.setattr(runs, "STOP_POLLS", 0)
    args = await _args(db, ["remote", "broken"])
    await _runner_device(db, args["current_user"].id)
    await db.commit()
    ready = asyncio.Event()

    async def agent(*, user_message, session_id, user_id, db, project_id, **kwargs):
        if user_message == "broken":
            await ready.wait()
            raise ValueError("broken")
        db.add(DeviceJob(device_id=RUNNER_ID, owner_user_id=user_id, session_id=session_id,
                         workspace_id=project_id, folder=POOL_FOLDER, profile="governed", status="running",
                         turn_state="accepted", turn_id=uuid.uuid4().hex, turn_count=1))
        await db.commit()
        ready.set()
        await asyncio.Event().wait()
        yield

    chain = asyncio.create_task(execute_agent_chain(db, **args, run_agent_fn=agent))
    try:
        async with asyncio.timeout(4):
            while True:
                async with args["session_factory"]() as other:
                    job = await other.scalar(select(DeviceJob).where(DeviceJob.stop_state == "pending"))
                    if job:
                        run = await _read(args["session_factory"], args["template_id"])
                        assert run.status == "stopping" and run.completed_at is None
                        if late:
                            with pytest.raises(ValueError):
                                await chain
                            await settle_interrupted_turns(other, trigger=TRIGGER_SWEEP)
                            await other.commit()
                            assert (await _read(args["session_factory"], args["template_id"])).status == "stopping"
                        else:
                            assert not chain.done()
                        job.status, job.turn_state, job.stop_state = "idle", "done", None
                        await other.commit()
                        if late:
                            await settle_interrupted_turns(other, trigger=TRIGGER_SWEEP)
                            await other.commit()
                        break
                await asyncio.sleep(0.01)
            with pytest.raises(ValueError):
                await chain
    finally:
        if not chain.done():
            chain.cancel()
        await asyncio.gather(chain, return_exceptions=True)
    run = await _read(args["session_factory"], args["template_id"])
    assert run.status == "failed" and run.completed_at
    assert run.step_results[0]["job_id"] == job.id
    assert run.step_results[0]["status"] == "completed"


async def test_self_cancelled_branch_stops_blocked_sibling(db):
    args = await _args(db, ["blocked", "cancel"])
    ready = asyncio.Event()

    async def agent(*, user_message, **kwargs):
        if user_message == "cancel":
            await ready.wait()
            raise asyncio.CancelledError()
        ready.set()
        await asyncio.Event().wait()
        yield

    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(execute_agent_chain(db, **args, run_agent_fn=agent), 3)
    run = await _read(args["session_factory"], args["template_id"])
    assert run.status == "cancelled" and run.completed_at


async def test_simultaneous_submissions_reserve_only_one_run(db, monkeypatch):
    args = await _args(db, ["write"])
    barrier = asyncio.Barrier(2)
    calls = []

    async def agent(*, session_id, **kwargs):
        calls.append(session_id)
        yield SimpleNamespace(role="assistant", content="done")

    async def submit():
        async with args["session_factory"]() as other:
            original = other.get

            async def concurrent_get(model, *params, **options):
                row = await original(model, *params, **options)
                if model is AgentChainRun and row is None:
                    await barrier.wait()
                return row

            monkeypatch.setattr(other, "get", concurrent_get)
            return await execute_agent_chain(other, **args, run_agent_fn=agent, idempotency_key="concurrent")

    one, two = await asyncio.wait_for(asyncio.gather(submit(), submit()), 5)
    assert one["id"] == two["id"]
    assert len(calls) == 1
    assert (await _read(args["session_factory"], args["template_id"])).status == "completed"


async def test_cancellation_during_reservation_settles_the_key(db, monkeypatch):
    args = await _args(db, ["write"])
    reserved, release = asyncio.Event(), asyncio.Event()
    original = execution.start_run

    async def reserve(*params):
        result = await original(*params)
        reserved.set()
        await release.wait()
        return result

    monkeypatch.setattr(execution, "start_run", reserve)
    args["idempotency_key"] = "abort-start"
    chain = asyncio.create_task(execute_agent_chain(db, **args))
    await asyncio.wait_for(reserved.wait(), 3)
    chain.cancel()
    await asyncio.sleep(0)
    chain.cancel()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await chain
    replay = await execute_agent_chain(db, **args)
    assert replay["status"] == "cancelled" and replay["step_results"] == []
