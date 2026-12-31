from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import DeviceJob, Project, Session, User
from app.services.devices import chat_turn
from app.services.devices.chat_turn import EXECUTION_TARGET_METADATA_KEY, DeviceTurnStarted
from app.services.devices.job_state import STATUS_IDLE, STATUS_WAITING
from app.services.session.children.ended import child_turn_ended
from app.services.session_contracts.child_limits import (
    CHILD_TASK_KEY,
    ORIGIN_CHILD,
    STATE_FINISHED,
    STATE_QUEUED,
    STATE_RUNNING,
)
from tests.alembic_model_parity_support import migrated_database, requires_postgres

pytestmark = requires_postgres

BOUND_S = 30
DISPATCH_S = 0.3


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[object]:
    with migrated_database("postgresql", Path(tmp_path_factory.mktemp("children-race"))) as migrated:
        yield migrated


def _child(parent: Session, state: str, index: int) -> Session:
    return Session(id=str(uuid.uuid4()), user_id=parent.user_id, project_id=parent.project_id, agent_type="diagnosis",
                   status="active", origin=ORIGIN_CHILD, parent_session_id=parent.id, sub_agent_depth=1,
                   metadata_={CHILD_TASK_KEY: {"title": f"Task {index}", "prompt": f"Task {index}", "state": state,
                                               "index": index}})


async def _family(factory) -> list[str]:
    async with factory() as db:
        name = f"children-{uuid.uuid4().hex[:8]}"
        user = User(username=name, email=f"{name}@example.com", password_hash="synthetic")
        project = Project(name=name, config={"children": {"max_parallel": 2}})
        db.add_all([user, project])
        await db.flush()
        parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                         metadata_={})
        db.add(parent)
        await db.flush()
        children = [_child(parent, state, index) for index, state in
                    enumerate((STATE_RUNNING, STATE_RUNNING, STATE_QUEUED, STATE_QUEUED))]
        db.add_all(children)
        await db.flush()
        for ended in children[:2]:
            db.add(DeviceJob(owner_user_id=user.id, session_id=ended.id, workspace_id=project.id, folder="",
                             profile="governed", status=STATUS_IDLE, turn_count=1, turn_prompt="done",
                             turn_state="done", turn_id=uuid.uuid4().hex))
        await db.commit()
        return [child.id for child in children]


async def _slow_dispatch(db, *, user_id, prompt, target, session_id, **_options):
    await asyncio.sleep(DISPATCH_S)  # long enough for the other ending sibling to read the same queue
    child = await db.get(Session, session_id)
    job = DeviceJob(owner_user_id=user_id, session_id=session_id, workspace_id=child.project_id, folder="",
                    profile="governed", status=STATUS_WAITING, turn_count=1, turn_prompt=prompt, turn_state="pending",
                    turn_id=uuid.uuid4().hex)
    db.add(job)
    await db.flush()
    return DeviceTurnStarted(session=child, job_id=job.id)


async def _race(url: str, monkeypatch: pytest.MonkeyPatch) -> tuple[list[str], dict[str, int]]:
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(chat_turn, "start_device_turn", _slow_dispatch)
    try:
        ids = await _family(factory)

        async def end(child_id: str) -> None:
            async with factory() as db:
                await child_turn_ended(db, child_id, failed=False)
                await db.commit()

        await asyncio.wait_for(asyncio.gather(end(ids[0]), end(ids[1])), BOUND_S)
        async with factory() as db:
            states = [(await db.get(Session, child_id)).metadata_[CHILD_TASK_KEY]["state"] for child_id in ids]
            rows = await db.execute(select(DeviceJob.session_id, func.count()).where(
                DeviceJob.session_id.in_(ids[2:])).group_by(DeviceJob.session_id))
            return states, dict(rows.all())
    finally:
        await engine.dispose()


def test_two_siblings_ending_at_once_start_each_queued_child_once_and_within_the_limit(database, monkeypatch):
    states, jobs = asyncio.run(_race(database.url, monkeypatch))

    assert states == [STATE_FINISHED, STATE_FINISHED, STATE_RUNNING, STATE_RUNNING]
    assert sorted(jobs.values()) == [1, 1]


async def _busy_parent_and_last_child(factory) -> tuple[str, str, str]:
    async with factory() as db:
        name = f"report-{uuid.uuid4().hex[:8]}"
        user = User(username=name, email=f"{name}@example.com", password_hash="synthetic")
        project = Project(name=name, config={})
        db.add_all([user, project])
        await db.flush()
        parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                         metadata_={EXECUTION_TARGET_METADATA_KEY: {"kind": "device", "device_id": "runner-x",
                                                                    "pool": True, "profile": "governed"}})
        db.add(parent)
        await db.flush()
        child = _child(parent, STATE_RUNNING, 0)
        db.add(child)
        await db.flush()
        own = DeviceJob(owner_user_id=user.id, session_id=parent.id, workspace_id=project.id, folder="",
                        profile="governed", status=STATUS_WAITING, turn_count=1, turn_prompt="Plan",
                        turn_state="pending", turn_id=uuid.uuid4().hex)
        db.add(own)
        db.add(DeviceJob(owner_user_id=user.id, session_id=child.id, workspace_id=project.id, folder="",
                         profile="governed", status=STATUS_IDLE, turn_count=1, turn_prompt="Task 0",
                         turn_state="done", turn_id=uuid.uuid4().hex))
        await db.commit()
        return parent.id, own.id, child.id


async def _report_race(url: str, monkeypatch: pytest.MonkeyPatch) -> int:
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(chat_turn, "start_device_turn", _slow_dispatch)
    try:
        parent_id, own_id, child_id = await _busy_parent_and_last_child(factory)

        async def parent_turn_ends() -> None:
            async with factory() as db:
                (await db.get(DeviceJob, own_id)).status = STATUS_IDLE
                await db.flush()
                await child_turn_ended(db, parent_id, failed=False)
                await db.commit()

        async def last_child_ends() -> None:
            async with factory() as db:
                await child_turn_ended(db, child_id, failed=False, said="Seven endpoints.")
                await db.commit()

        await asyncio.wait_for(asyncio.gather(parent_turn_ends(), last_child_ends()), BOUND_S)
        async with factory() as db:
            return (await db.execute(select(func.count()).where(DeviceJob.session_id == parent_id,
                                                                DeviceJob.id != own_id))).scalar_one()
    finally:
        await engine.dispose()


def test_the_parents_turn_end_and_the_last_childs_end_at_once_report_exactly_once(database, monkeypatch):
    assert asyncio.run(_report_race(database.url, monkeypatch)) == 1
