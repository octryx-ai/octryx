"""Runs that start the same external write at once: one sends, the other stops at the open write."""

from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.platform import external_writes
from tests.conftest import shared_test_session_factory as factory
from tests.workflow_run_write_race_support import Race, add_earlier_write, assert_one_sent, seed_runs

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]
COMMENT, STEP = "scm_comment:42:review", "tool_step:notify:abc"


@pytest.mark.parametrize("slot", [COMMENT, STEP])
async def test_a_write_begun_during_the_lookup_of_an_older_one_is_seen(db, slot):
    earlier, first, second = await seed_runs(factory, 3)
    await add_earlier_write(factory, earlier, slot)
    race = Race(factory)
    assert_one_sent(race, await race.run((first, slot), (second, slot), content="verdict two"))


async def test_no_transaction_is_open_while_the_target_is_asked(db):
    earlier, own = await seed_runs(factory, 2)
    await add_earlier_write(factory, earlier, COMMENT)
    open_during_lookup = []
    async with factory() as session:
        run = await session.get(WorkflowRun, own)

        async def lookup(_ref):
            open_during_lookup.append(session.in_transaction())

        async def send(_ref):
            raise AssertionError("an open write is never sent again")

        for _ in range(2):
            outcome = await external_writes.send_once(session, run, slot=COMMENT, send=send, lookup=lookup)
            assert outcome.result["code"] == external_writes.UNCERTAIN_CODE
        assert list(external_writes.awaited(run)) == [COMMENT]
    assert open_during_lookup == [False, False]
