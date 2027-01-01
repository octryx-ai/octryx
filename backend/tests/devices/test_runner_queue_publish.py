"""Open chats hear that a runner took a waiting turn only once the claim is committed."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.models import DeviceJob
from app.services.devices.hub import device_hub
from app.services.devices.jobs_channel import EVENT_TYPE, DeviceJobHandlers
from app.services.devices.runner_queue import claim_waiting
from app.services.policy_evaluation import runtime as policy_runtime
from app.services.session.stream import session_stream_manager
from tests.devices.test_runner_pool import _pool_send, _runners_on  # noqa: F401 - fixture
from tests.devices.test_runner_queue import _busy_runner


@pytest.fixture
def published(monkeypatch) -> list[tuple[str, dict]]:
    seen: list[tuple[str, dict]] = []

    async def publish(session_id, event_type, payload=None, **_kwargs):
        if event_type == EVENT_TYPE:
            seen.append((session_id, dict(payload or {})))

    monkeypatch.setattr(session_stream_manager, "publish", publish)
    return seen


@pytest.fixture(autouse=True)
def _own_transaction(monkeypatch) -> None:
    # The policy engine's upkeep commits a session of its own; the test client hands it the claim's session instead.
    async def skip(*, force: bool) -> None:
        return None

    monkeypatch.setattr(policy_runtime, "_maintain", skip)


async def _delivered() -> None:
    for _ in range(3):
        await asyncio.sleep(0)


async def _waiting(client, db, headers, user, published):
    runner, project, holder = await _busy_runner(client, db)
    assert (await _pool_send(client, headers, project.id)).status_code == 200
    job = (await db.execute(select(DeviceJob).where(DeviceJob.owner_user_id == user.id))).scalar_one()
    holder.status = "idle"
    await db.commit()
    await _delivered()
    published.clear()
    return runner, project, job


@pytest.mark.asyncio
async def test_a_claim_is_published_once_and_only_after_its_commit(client, db, auth_headers, auth_user, published):
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    assert [taken.id for taken in await claim_waiting(db, runner)] == [job.id]
    async with db.begin_nested():  # a released savepoint is not the commit
        pass
    await _delivered()
    assert published == []

    await db.commit()
    await db.commit()
    await _delivered()
    [(session_id, payload)] = published
    assert (session_id, payload["eventType"]) == (job.session_id, "turn_offered")
    assert (payload["job"]["id"], payload["job"]["turn_id"], payload["job"]["status"]) == (
        job.id, job.turn_id, "offered")
    assert (payload["job"]["device_id"], payload["job"]["device_name"]) == (runner.id, runner.name)


@pytest.mark.asyncio
async def test_a_rolled_back_claim_is_not_published_and_the_turn_is_taken_again(
        client, db, auth_headers, auth_user, published):
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    job_id = job.id
    assert await claim_waiting(db, runner)
    await db.rollback()
    await db.commit()
    await _delivered()
    assert published == []
    await db.refresh(job)
    await db.refresh(runner)
    assert (job.status, job.device_id, job.turn_prompt) == ("waiting_runner", None, "Fix the add function")

    connection = device_hub._connections[runner.id]  # the runner's next tick, as after a reconnect
    await DeviceJobHandlers().tick(db, connection)
    await db.commit()
    await _delivered()
    assert [body["job_id"] for kind, body in connection.sent if kind == "job_offer"] == [job_id]
    assert [payload["eventType"] for _session, payload in published] == ["turn_offered"]


@pytest.mark.asyncio
async def test_a_claim_in_a_rolled_back_savepoint_is_not_published(client, db, auth_headers, auth_user, published):
    runner, _project, job = await _waiting(client, db, auth_headers, auth_user, published)
    with pytest.raises(ValueError, match="undone"):
        async with db.begin_nested():
            assert await claim_waiting(db, runner)
            raise ValueError("undone")
    await db.commit()
    await _delivered()
    assert published == []
    await db.refresh(job)
    assert job.status == "waiting_runner"


@pytest.mark.asyncio
async def test_turns_taken_together_are_published_together_oldest_first(
        client, db, auth_headers, auth_user, published):
    runner, project, first = await _waiting(client, db, auth_headers, auth_user, published)
    runner.max_parallel_jobs, runner.paused = 4, True
    await db.commit()
    assert (await _pool_send(client, auth_headers, project.id)).status_code == 200
    second = (await db.execute(select(DeviceJob).where(
        DeviceJob.owner_user_id == auth_user.id, DeviceJob.id != first.id))).scalar_one()
    runner.paused = False
    await db.commit()
    await _delivered()
    published.clear()

    assert [taken.id for taken in await claim_waiting(db, runner)] == [first.id, second.id]
    await _delivered()
    assert published == []
    await db.commit()
    await _delivered()
    assert [payload["job"]["id"] for _session, payload in published] == [first.id, second.id]


@pytest.mark.asyncio
async def test_a_refused_waiting_turn_is_published_after_the_commit(client, db, auth_headers, auth_user, published):
    runner, project, job = await _waiting(client, db, auth_headers, auth_user, published)
    project.config = {**(project.config or {}), "server_runners": "forbidden"}
    await db.commit()
    assert await claim_waiting(db, runner)
    await _delivered()
    assert published == []
    await db.commit()
    await _delivered()
    [(session_id, payload)] = published
    assert (session_id, payload["eventType"]) == (job.session_id, "job_rejected")
    assert (payload["job"]["status"], payload["job"]["status_reason"]) == ("rejected", "server_runners_forbidden")
