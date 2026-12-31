"""Two open transactions on one device turn or tool job: the one that commits first decides, the other sees it."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import DeviceJob, DeviceJobApproval, DeviceToolJob, Message, Project, Session, UserDevice
from app.services.devices import tool_jobs
from app.services.devices.job_events import apply_event
from app.services.devices.job_recovery import fail_stalled_turns
from app.services.devices.job_sweep import sweep_silent_devices
from app.services.devices.jobs import mark_lost_jobs, start_turn
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.services.devices.seat_call import ANSWER_KEY, finish_call
from app.services.policy_evaluation import runtime as policy_runtime
from app.time_utils import utc_now
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.devices.device_support import keyed_device, user_named

pytestmark = [requires_postgres, pytest.mark.asyncio]
BOUND_S = 15


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[object]:
    with migrated_database("postgresql", Path(tmp_path_factory.mktemp("job-races"))) as migrated:
        yield migrated


@pytest_asyncio.fixture
async def factory(database, monkeypatch):
    async def skip(*, force: bool) -> None:
        return None

    monkeypatch.setattr(policy_runtime, "_maintain", skip)  # its upkeep opens the application's own database
    engine = create_async_engine(database.url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest_asyncio.fixture
async def gone(factory):
    async with factory() as db:
        name = f"race-{uuid.uuid4().hex[:8]}"
        user = await user_named(db, name)
        device, _private, _token = await keyed_device(db, user)
        device.last_seen_at = utc_now() - timedelta(minutes=10)
        project = Project(name=name)
        db.add(project)
        await db.flush()
        chat = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", metadata_={})
        db.add(chat)
        await db.flush()
        job = await start_turn(db, owner_user_id=user.id, device=device, session_id=chat.id, workspace_id=project.id,
                               folder="/home/sample/src", profile="governed", prompt="Run the tests")
        job.status, job.turn_state = "running", "accepted"
        job.disconnected_at = utc_now() - timedelta(minutes=6)
        await db.commit()
        return SimpleNamespace(device_id=device.id, job_id=job.id, turn_id=job.turn_id, session_id=chat.id)


async def _blocked(factory, task: asyncio.Task) -> None:
    async with asyncio.timeout(BOUND_S), factory() as db:
        while not await db.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                                       " AND wait_event_type = 'Lock'")):
            assert not task.done(), "the second transaction did not wait for the first"
            await db.rollback()
            await asyncio.sleep(0.02)


async def _answer(db, gone) -> None:
    await apply_event(db, await db.get(DeviceJob, gone.job_id), "turn_finished",
                      {"turn_id": gone.turn_id, "status": "success", "result_text": "All green"}, limits={})


async def _outcome(factory, gone) -> tuple:
    async with factory() as db:
        job = await db.get(DeviceJob, gone.job_id)
        answers = (await db.execute(select(Message.content).where(Message.session_id == gone.session_id,
                                                                  Message.role == "assistant"))).scalars().all()
        return job.status, job.status_reason, list(answers)


async def _in_own_transaction(factory, work):
    async with factory() as db:
        result = await work(db)
        await db.commit()
        return result


@pytest.mark.parametrize("lose", [sweep_silent_devices, mark_lost_jobs], ids=["sweep", "route"])
async def test_an_answer_that_commits_first_is_never_marked_lost(factory, gone, lose):
    async with factory() as answering:
        await _answer(answering, gone)
        losing = asyncio.create_task(_in_own_transaction(factory, lose))
        await _blocked(factory, losing)
        await answering.commit()
    assert not await asyncio.wait_for(losing, BOUND_S)
    assert await _outcome(factory, gone) == ("idle", None, ["All green"])


async def test_a_loss_that_commits_first_is_never_replaced_by_the_answer(factory, gone):
    async with factory() as losing:
        assert [job.id for job in await mark_lost_jobs(losing, device_id=gone.device_id)] == [gone.job_id]
        answering = asyncio.create_task(_in_own_transaction(factory, lambda db: _answer(db, gone)))
        await _blocked(factory, answering)
        await losing.commit()
    await asyncio.wait_for(answering, BOUND_S)
    assert await _outcome(factory, gone) == ("device_lost", "device_offline", [])


async def test_a_reconnect_that_commits_first_keeps_the_turn(factory, gone):
    async with factory() as connecting:
        device = await connecting.get(UserDevice, gone.device_id, with_for_update=True)
        device.last_seen_at = utc_now()
        assert await DeviceJobHandlers().welcome_streams(connecting, device) == {gone.job_id: 0}
        sweeping = asyncio.create_task(_in_own_transaction(factory, sweep_silent_devices))
        await _blocked(factory, sweeping)
        await connecting.commit()
    assert await asyncio.wait_for(sweeping, BOUND_S) == 0
    assert (await _outcome(factory, gone))[0] == "running"


async def test_a_delivery_that_commits_first_is_never_timed_out(factory, gone):
    async with factory() as db:
        job = DeviceToolJob(purpose="check_proof", candidates=[gone.device_id], steps=[], timeout_seconds=600,
                            created_at=utc_now() - timedelta(seconds=601))
        db.add(job)
        await db.commit()
    async with factory() as delivering:
        await delivering.execute(update(DeviceToolJob).where(DeviceToolJob.id == job.id).values(
            state="sent", device_id=gone.device_id, sent_at=utc_now()))
        expiring = asyncio.create_task(_in_own_transaction(factory, tool_jobs.expire))
        await _blocked(factory, expiring)
        await delivering.commit()
    assert await asyncio.wait_for(expiring, BOUND_S) == 0
    async with factory() as db:
        assert (await db.get(DeviceToolJob, job.id)).state == "sent"


@pytest_asyncio.fixture
async def silent(factory, gone):
    async with factory() as db:
        await db.execute(update(DeviceJob).where(DeviceJob.id == gone.job_id).values(
            disconnected_at=None, updated_at=utc_now() - timedelta(minutes=11)))
        await db.commit()
    return gone


async def test_an_answer_that_commits_first_is_never_marked_stalled(factory, silent):
    async with factory() as answering:
        await _answer(answering, silent)
        stalling = asyncio.create_task(_in_own_transaction(factory, fail_stalled_turns))
        await _blocked(factory, stalling)
        await answering.commit()
    assert await asyncio.wait_for(stalling, BOUND_S) == []
    assert await _outcome(factory, silent) == ("idle", None, ["All green"])


async def test_a_stall_that_commits_first_is_never_replaced_by_the_answer(factory, silent):
    async with factory() as stalling:
        assert [job.id for job in await fail_stalled_turns(stalling)] == [silent.job_id]
        answering = asyncio.create_task(_in_own_transaction(factory, lambda db: _answer(db, silent)))
        await _blocked(factory, answering)
        await stalling.commit()
    await asyncio.wait_for(answering, BOUND_S)
    assert await _outcome(factory, silent) == ("idle", "turn_stalled", [])


async def test_a_question_that_commits_first_keeps_the_silent_turn(factory, silent):
    async with factory() as asking:
        job = await asking.get(DeviceJob, silent.job_id, with_for_update=True)
        asking.add(DeviceJobApproval(request_id="r1", job_id=job.id, owner_user_id=job.owner_user_id, tool="Bash",
                                     expires_at=utc_now() + timedelta(minutes=5)))
        await asking.flush()
        stalling = asyncio.create_task(_in_own_transaction(factory, fail_stalled_turns))
        await _blocked(factory, stalling)
        await asking.commit()
    assert await asyncio.wait_for(stalling, BOUND_S) == []
    assert (await _outcome(factory, silent))[0] == "running"


async def test_an_answer_that_commits_at_the_seat_deadline_is_returned(factory, silent):
    answer = {"turn_id": silent.turn_id, "text": "in time"}

    async def no_sleep(_seconds: float) -> None:
        return None

    async def wait(db):
        job, thread = await db.get(DeviceJob, silent.job_id), await db.get(Session, silent.session_id)
        return await finish_call(db, job, thread, timeout=0, sleep=no_sleep, clock=lambda: 0.0)

    async with factory() as storing:
        (await storing.get(Session, silent.session_id)).metadata_ = {ANSWER_KEY: answer}
        await storing.commit()
    async with factory() as answering:
        await _answer(answering, silent)
        waiting = asyncio.create_task(_in_own_transaction(factory, wait))
        await _blocked(factory, waiting)
        await answering.commit()
    assert await asyncio.wait_for(waiting, BOUND_S) == answer
    async with factory() as db:
        assert (await db.get(DeviceJob, silent.job_id)).stop_state is None
