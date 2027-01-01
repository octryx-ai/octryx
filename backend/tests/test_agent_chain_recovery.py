"""A chain whose process died ends with its device jobs; a chain somebody still drives is left alone."""

import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import AgentChainRun, AuditLog, DeviceJob, Session
from app.models.runtime.process_lease import RuntimeProcessLease
from app.services.agent_chain import execute_agent_chain
from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
from app.services.runtime_ownership.process_identity import current_process_id
from app.services.runtime_ownership.settlement import TRIGGER_STARTUP, TRIGGER_SWEEP
from app.time_utils import utc_now
from tests.scripted_pool_support import POOL_FOLDER, RUNNER_ID, _runner_device
from tests.test_agent_chain_failures import _args, _read

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


async def _lease(db, owner, seconds):
    now = utc_now()
    db.add(RuntimeProcessLease(id=owner, started_at=now, heartbeat_at=now, expires_at=now + timedelta(seconds=seconds)))
    await db.commit()


async def _orphan(db, args, *, owner, age=timedelta(0), jobs=()):
    user = args["current_user"]
    template_id = args["template_id"]
    await _runner_device(db, user.id)
    then = utc_now() - age
    run = AgentChainRun(id=str(uuid.uuid4()), template_id=template_id, started_by=user.id,
                        status="running", owner_process_id=owner, started_at=then, input_payload={},
                        output_payload={})
    rows = []
    for name, job in jobs:
        session_id = str(uuid.uuid4())
        rows.append({"step_id": name, "name": name, "agent_type": "diagnosis", "session_id": session_id,
                     "status": "pending", "dispatched": False})
        if job is None:
            continue
        db.add(Session(id=session_id, user_id=user.id, agent_type="diagnosis", status="active", origin="sub_agent",
                       started_at=then))
        await db.flush()
        db.add(DeviceJob(device_id=RUNNER_ID, owner_user_id=user.id, session_id=session_id, folder=POOL_FOLDER,
                         profile="governed", turn_id=uuid.uuid4().hex, turn_count=1, **job))
    run.step_results = rows
    db.add(run)
    await db.commit()
    return run


async def _sweep(db, trigger=TRIGGER_SWEEP):
    settlement = await settle_interrupted_turns(db, trigger=trigger)
    await db.commit()
    return settlement


@pytest.mark.parametrize("trigger", [TRIGGER_STARTUP, TRIGGER_SWEEP])
@pytest.mark.parametrize("expired_row", [True, False])
async def test_dead_owner_stops_device_jobs_before_the_final_state(db, trigger, expired_row):
    args = await _args(db, ["one"])
    owner = str(uuid.uuid4())
    if expired_row:
        await _lease(db, owner, -1)
    run = await _orphan(db, args, owner=owner, jobs=[
        ("working", {"status": "running", "turn_state": "accepted"}),
        ("undelivered", {"status": "offered", "turn_state": "pending"}),
        ("finished", {"status": "idle", "turn_state": "done"}),
        ("broken", {"status": "failed", "turn_state": "done", "status_reason": "engine_failed"}),
        ("never", None),
    ])
    assert (await _sweep(db, trigger)).chains == 1
    await db.refresh(run)
    assert run.status == "stopping" and run.completed_at is None
    working = await db.scalar(select(DeviceJob).where(DeviceJob.session_id == run.step_results[0]["session_id"]))
    assert working.stop_state == "pending"

    working.status, working.turn_state, working.status_reason = "idle", "cancelled", "stopped_by_owner"
    await db.commit()
    assert (await _sweep(db)).chains == 0
    await db.refresh(run)
    assert run.status == "failed" and run.completed_at and run.error.startswith("agent_chain_interrupted")
    assert [row["status"] for row in run.step_results] == [
        "cancelled", "cancelled", "completed", "failed", "not_started"]
    audits = (await db.scalars(select(AuditLog).where(AuditLog.resource_id == run.id))).all()
    assert [row.details["owner_process_id"] for row in audits] == [owner]


async def test_live_owner_keeps_its_chain(db):
    args = await _args(db, ["one"])
    owner = str(uuid.uuid4())
    await _lease(db, owner, 60)
    run = await _orphan(db, args, owner=owner, age=timedelta(days=3),
                        jobs=[("working", {"status": "running", "turn_state": "accepted"})])
    assert (await _sweep(db)).chains == 0
    await db.refresh(run)
    job = await db.scalar(select(DeviceJob).where(DeviceJob.session_id == run.step_results[0]["session_id"]))
    assert run.status == "running" and job.stop_state is None


@pytest.mark.parametrize("trigger", [TRIGGER_STARTUP, TRIGGER_SWEEP])
async def test_row_without_owner_waits_until_no_step_can_still_run(db, trigger):
    args = await _args(db, ["one"])
    done = {"status": "idle", "turn_state": "done"}
    old = await _orphan(db, args, owner=None, age=timedelta(hours=5), jobs=[("one", done)])
    recent = await _orphan(db, args, owner=None, age=timedelta(minutes=30), jobs=[("one", done)])
    # A long chain of an older release: started long ago, its current step only just now.
    advancing = await _orphan(db, args, owner=None, age=timedelta(hours=5), jobs=[("one", done)])
    session = await db.get(Session, advancing.step_results[0]["session_id"])
    session.started_at = utc_now()
    await db.commit()
    assert (await _sweep(db, trigger)).chains == 1
    for run, expected in ((old, "failed"), (recent, "running"), (advancing, "running")):
        await db.refresh(run)
        assert run.status == expected


async def test_run_stores_its_process(db):
    args = await _args(db, ["one"])

    async def agent(**kwargs):
        yield SimpleNamespace(role="assistant", content="ok")

    await execute_agent_chain(db, **args, run_agent_fn=agent)
    run = await _read(args["session_factory"], args["template_id"])
    assert run.status == "completed" and run.owner_process_id == current_process_id()


@pytest.mark.parametrize("last", [True, False])
async def test_recovered_chain_is_not_revived_by_its_late_process(db, last):
    args = await _args(db, ["one"] if last else ["one", "two"])
    args["session_factory"], factory = None, args["session_factory"]
    if not last:
        from app.models import AgentChainTemplate

        template = await db.get(AgentChainTemplate, args["template_id"])
        template.steps_json = [{**step, "execution_mode": "sequential", "parallel_group": None}
                               for step in template.steps_json]
        await db.commit()
    calls = []

    async def agent(*, user_message, **kwargs):
        calls.append(user_message)
        async with factory() as other:  # this process holds no lease: another one takes the run over
            await _sweep(other)
        yield SimpleNamespace(role="assistant", content="late")

    with pytest.raises(HTTPException) as refused:
        await execute_agent_chain(db, **args, run_agent_fn=agent)
    assert refused.value.status_code == 409 and calls == ["one"]
    run = await _read(factory, args["template_id"])
    assert run.status == "failed" and run.error.startswith("agent_chain_interrupted")
