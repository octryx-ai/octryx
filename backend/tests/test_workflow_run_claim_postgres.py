"""On real PostgreSQL the run claim is a row lock that ``release_for_external_work`` releases. Needs
``OCTRYX_TEST_LEDGER_POSTGRES_URL``, a disposable database migrated to head."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import update

from app.models import WorkflowRun
from app.services.workflow_runs.external_step import release_for_external_work, resume_after_external_work
from app.services.workflow_runs.records import WorkflowRunError, lock_run
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.knowledge_retention_postgres_support import (
    UNGRANTED_ROW_WAIT,
    postgres_sessions,
    requires_postgres,
    until,
)

pytestmark = pytest.mark.asyncio


async def _seed_run(factory) -> str:
    async with factory() as session:
        workspace_id = await seed_workspace(session)
        user_id = await seed_member(session, workspace_id=workspace_id)
        run = WorkflowRun(workflow_kind="phased", workflow_key="afs4-claim", requested_by=user_id,
                          project_id=workspace_id, current_node_id="docs_in_knowledge",
                          node_state={"entry": 1}, context={})
        session.add(run)
        await session.commit()
        return run.id


@requires_postgres
async def test_a_released_step_lets_a_stop_in_and_then_records_nothing():
    engine, factory = postgres_sessions()
    try:
        run_id = await _seed_run(factory)
        async with factory() as step, factory() as rival, factory() as observer:
            run = await step.get(WorkflowRun, run_id)
            await lock_run(step, run)

            # Held: the rival's claim waits on the row.
            other = await rival.get(WorkflowRun, run_id)
            waiting = asyncio.create_task(lock_run(rival, other))
            await until(observer, UNGRANTED_ROW_WAIT, 1)
            assert not waiting.done()

            # Released explicitly: the rival gets the row, stops the run and commits.
            held = await release_for_external_work(step, run, key="docs_in_knowledge#1", facts={})
            await asyncio.wait_for(waiting, timeout=10)
            await rival.execute(update(WorkflowRun).where(WorkflowRun.id == run_id).values(status="stopped"))
            await rival.commit()

            with pytest.raises(WorkflowRunError) as moved:
                await resume_after_external_work(step, run, held, {})
            assert moved.value.code == "run_moved_on"
            await step.rollback()
    finally:
        await engine.dispose()


@requires_postgres
async def test_poll_drops_ci_read_when_another_session_reenters_the_watch(monkeypatch):
    from app.services.workflow_runs import watch
    from app.services.workflow_runs.platform.ci import CiResult
    from app.services.workflow_runs.states import STATUS_WAITING, WAITING_WATCH

    engine, factory = postgres_sessions()
    try:
        run_id = await _seed_run(factory)
        async with factory() as setup:
            run = await setup.get(WorkflowRun, run_id)
            run.status, run.waiting_kind = STATUS_WAITING, WAITING_WATCH
            await setup.commit()

        async def read_ci(_db, current):
            if current.id != run_id:
                return None, None
            async with factory() as writer:
                other = await lock_run(writer, await writer.get(WorkflowRun, run_id))
                other.node_state = {"entry": 2}
                await writer.commit()
            return None, CiResult("github", "running", sha="previous")

        monkeypatch.setattr(watch, "_poll_run", read_ci)
        async with factory() as reader:
            await asyncio.wait_for(watch.poll_watching_runs(reader), timeout=10)
        async with factory() as observer:
            latest = await observer.get(WorkflowRun, run_id)
            assert latest.node_state["entry"] == 2
            assert "ci" not in latest.context
    finally:
        await engine.dispose()


@requires_postgres
async def test_two_restarted_workers_cannot_apply_the_same_checkpoint_twice():
    engine, factory = postgres_sessions()
    try:
        run_id = await _seed_run(factory)
        async with factory() as owner:
            run = await lock_run(owner, await owner.get(WorkflowRun, run_id))
            held = await release_for_external_work(owner, run, key="work#1", facts={"revision": 1})

        async def resume(worker):
            async with factory() as db:
                run = await db.get(WorkflowRun, run_id)
                try:
                    await resume_after_external_work(db, run, held, {"revision": 1})
                except WorkflowRunError as error:
                    assert error.code == "run_moved_on"
                    await db.rollback()
                    return None
                run.context = {**run.context, "accepted_by": worker}
                await db.commit()
                return worker

        results = await asyncio.wait_for(asyncio.gather(resume("a"), resume("b")), timeout=10)
        assert results.count(None) == 1
        async with factory() as reader:
            saved = await reader.get(WorkflowRun, run_id)
            assert saved.context["accepted_by"] in results
            assert not saved.context["action_in_flight"]
            assert saved.state_version == held.state_version + 1
    finally:
        await engine.dispose()
