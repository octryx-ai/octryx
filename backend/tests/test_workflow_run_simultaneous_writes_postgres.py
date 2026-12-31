"""On real PostgreSQL two first sends are serialized by an advisory lock that ends before anything is sent."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.models import WorkflowRun
from app.models.runtime.secure_work import WorkItem
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.workflow_run_write_race_support import Race, add_earlier_write, assert_one_sent, seed_runs

pytestmark = requires_postgres
SLOTS = ["scm_comment:42:review", "tool_step:notify:abc", "jira.issue:ticket"]
ROUNDS = 5


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    with migrated_database("postgresql", tmp_path_factory.mktemp("writes")) as migrated:
        yield migrated.url


def _on(url, scenario):
    async def body():
        engine = create_async_engine(url, poolclass=NullPool)
        try:
            await asyncio.wait_for(scenario(async_sessionmaker(engine, expire_on_commit=False)), 60)
        finally:
            await engine.dispose()

    asyncio.run(body())


@pytest.mark.parametrize("slot", SLOTS)
def test_two_first_sends_of_one_write_send_once(database, slot):
    async def scenario(factory):
        for _ in range(ROUNDS):
            race = Race(factory)
            assert_one_sent(race, await race.run(*((run, slot) for run in await seed_runs(factory))))

    _on(database, scenario)


def test_two_first_sends_of_one_work_item_send_once(database):
    async def scenario(factory):
        runs = await seed_runs(factory)
        async with factory() as db:
            loaded = [await db.get(WorkflowRun, run) for run in runs]
            item = WorkItem(title="Case", project_id=loaded[0].project_id, source_type="platform",
                            source_key="CASE-1")
            db.add(item)
            await db.flush()
            for run in loaded:
                run.work_item_id = item.id
            await db.commit()
        race = Race(factory)
        assert_one_sent(race, await race.run(*((run, SLOTS[0]) for run in runs)))

    _on(database, scenario)


def test_a_write_begun_during_the_lookup_of_an_older_one_is_seen(database):
    async def scenario(factory):
        earlier, *runs = await seed_runs(factory, 3)
        await add_earlier_write(factory, earlier, SLOTS[0])
        race = Race(factory)
        assert_one_sent(race, await race.run(*((run, SLOTS[0]) for run in runs), content="verdict two"))

    _on(database, scenario)


def test_different_writes_are_in_flight_together(database):
    async def scenario(factory):
        race = Race(factory)
        outcomes = await race.run(*zip(await seed_runs(factory), SLOTS[:2], strict=True))
        assert [outcome.ok for outcome in outcomes] == [True, True] and len(race.sent) == 2

    _on(database, scenario)
