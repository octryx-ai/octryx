"""Several workers polling one source watch at once on a real, migrated PostgreSQL, while the source keeps changing:
every change starts its flow exactly once and none is skipped. Skipped unless ``OCTRYX_TEST_POSTGRES_URL`` is set."""

from __future__ import annotations

import asyncio
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Project, SourceWatch, Task, TriggerDelivery, TriggerEvent
from app.models.project.task import WORKFLOW_RUN_BINDING
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_watch import SOURCE_NEW, watch_source
from app.services.workflow_runs.sources.contract import register_source, unregister_source
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.support.model_policy_support import seed_workspace

pytestmark = requires_postgres

FEED = "synthetic_feed"
POLLERS = 4
ROUNDS = 6


def _item(index: int, at: datetime) -> dict:
    moment = at.isoformat().replace("+00:00", "Z")
    return {"id": f"F-{index}", "title": f"Request {index}", "created_at": moment, "updated_at": moment}


async def _seed(maker) -> tuple[str, str, str]:
    async with maker() as db:
        seeded = await seed_workspace(db)
        project = await db.get(Project, seeded.project.id)
        project.config = {**dict(project.config or {}), "flows": {"sources": {FEED: {}}}}
        task = Task(project_id=project.id, owner_id=seeded.author.id, name="Feed watch", is_active=True,
                    dispatch_binding=WORKFLOW_RUN_BINDING, config={"flow": {"when": [
                        {"type": SOURCE_NEW, "source": FEED, "filter": {}, "quiet_minutes": 0, "external": False}]}})
        db.add(task)
        await db.commit()
        return project.id, seeded.author.id, task.id


async def _round(url: str) -> dict:
    engine = create_async_engine(url, pool_size=POLLERS * 2 + 4, max_overflow=0)
    feed: list[dict] = []
    start = datetime.now(UTC) + timedelta(minutes=1)  # after the first read's mark: every item is a change

    async def adapter(_db, _request):
        seen = list(feed)
        await asyncio.sleep(random.uniform(0, 0.05))  # pollers finish in any order, as replicas do
        return {"items": seen, "next_cursor": None}

    register_source(FEED, adapter)
    try:
        maker = async_sessionmaker(engine, expire_on_commit=False)
        workspace_id, owner_id, task_id = await _seed(maker)

        async def poll() -> str:
            try:
                async with maker() as db:
                    return str(await watch_source(db, workspace_id, FEED, owner_id))
            except Exception as error:  # noqa: BLE001 - the first poll's row may race; the next tick reads again
                return type(error).__name__

        async def due() -> None:
            async with maker() as db:
                await db.execute(update(SourceWatch).values(last_polled_at=None))
                await db.commit()

        async def arrive(first_index: int) -> None:
            for index in range(first_index, first_index + 3):
                await asyncio.sleep(random.uniform(0, 0.03))  # changes land while the pollers read
                feed.append(_item(index, start + timedelta(seconds=index // 2)))  # some share one updated_at

        first = await asyncio.gather(*(poll() for _ in range(POLLERS)))  # every replica's first read at once
        for round_index in range(ROUNDS):
            await due()
            await asyncio.gather(arrive(round_index * 3), *(poll() for _ in range(POLLERS)))
        await due()
        await poll()  # a calm tick after the storm reads whatever a regressed mark left
        scheduler_calls: list = []

        async def run_task_now(task, **kwargs):
            scheduler_calls.append((task, kwargs.get("trigger_id")))
            return {"task_run_id": f"run-{len(scheduler_calls)}"}

        scheduler = SimpleNamespace(run_task_now=run_task_now)
        await asyncio.gather(*(dispatch_pending(maker, scheduler=scheduler) for _ in range(POLLERS)))
        async with maker() as db:
            subjects = (await db.execute(select(TriggerEvent.subject_id, func.count()).where(
                TriggerEvent.source == FEED).group_by(TriggerEvent.subject_id))).all()
            started = (await db.execute(select(TriggerDelivery.event_id).where(
                TriggerDelivery.task_id == task_id, TriggerDelivery.state == "started"))).scalars().all()
            states = (await db.execute(select(TriggerDelivery.state, TriggerDelivery.reason, func.count()).where(
                TriggerDelivery.task_id == task_id).group_by(TriggerDelivery.state, TriggerDelivery.reason))).all()
        return {"first": first, "subjects": dict(subjects), "started": started, "calls": scheduler_calls, "states": [tuple(row) for row in states],
                "total": len(feed)}
    finally:
        unregister_source(FEED)
        await engine.dispose()


def test_concurrent_pollers_start_every_change_once_and_skip_none(tmp_path: Path):
    with migrated_database("postgresql", tmp_path) as database:
        result = asyncio.run(_round(database.url))
    assert "0" in result["first"], result["first"]  # one replica took the baseline
    assert result["subjects"] == {f"{FEED}:F-{index}": 1 for index in range(result["total"])}, result["subjects"]
    assert len(result["started"]) == len(set(result["started"])) == result["total"], result["states"]
    assert sorted(event for _task, event in result["calls"]) == sorted(result["started"])
