"""The run card and the approvals view decide one tool approval at the same time: one wins, neither deadlocks."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Approval, User, WorkflowRun
from app.services.workflow_runs import engine as run_engine
from app.services.workflow_runs.access import require_run
from app.services.workflow_runs.approvals import decide_pending_approval
from app.services.workflow_runs.hitl_decisions import decide
from app.services.workflow_runs.records import WorkflowRunError
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace


async def _seed(factory):
    async with factory() as db:
        workspace = await seed_workspace(db)
        requester = await seed_member(db, workspace_id=workspace)
        approval = Approval(requested_by=requester, action="Approve tool execution for add_jira_comment",
                            status="pending")
        db.add(approval)
        await db.flush()
        run = WorkflowRun(project_id=workspace, workflow_kind="phased", workflow_key="race", requested_by=requester,
                          status="waiting", waiting_kind="awaiting_tool_approval", current_node_id="act", context={},
                          node_state={"entry": 1, "waiting": {"kind": "awaiting_tool_approval",
                                                              "approval_id": approval.id}})
        db.add(run)
        # The decision is a session approval: the requester may decide it on the card.
        from app.models import Session

        session = Session(user_id=requester, project_id=workspace, status="active", origin="chat", metadata_={})
        db.add(session)
        await db.flush()
        approval.session_id = session.id
        await db.commit()
        return run.id, approval.id, requester


async def _blocked(observer, pid, task):
    async with asyncio.timeout(15):
        while not await observer.scalar(text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": pid}):
            assert not task.done()
            await asyncio.sleep(0.02)


async def _card(db, run_id, requester):
    user = await db.get(User, requester)
    run = await require_run(db, run_id, user, write=True)
    return await decide(db, run, user=user, action="approve_tool", body={})


async def _race(url, first, reruns):
    engine = create_async_engine(url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        run_id, approval_id, requester = await _seed(factory)
        async with factory() as card, factory() as view, factory() as observer:
            if first == "card":
                user = await card.get(User, requester)
                run = await require_run(card, run_id, user, write=True)
                pid = await view.scalar(text("SELECT pg_backend_pid()"))
                rival = asyncio.create_task(decide_pending_approval(
                    view, approval_id=approval_id, resolved_by=requester, status="rejected"))
                await _blocked(observer, pid, rival)
                async with asyncio.timeout(15):  # the rival waits for the run and holds no approval meanwhile
                    assert await decide(card, run, user=user, action="approve_tool", body={})
                await card.commit()
                assert await rival is None
                await view.commit()
            else:
                assert await decide_pending_approval(
                    view, approval_id=approval_id, resolved_by=requester, status="approved")
                pid = await card.scalar(text("SELECT pg_backend_pid()"))
                rival = asyncio.create_task(_card(card, run_id, requester))
                await _blocked(observer, pid, rival)
                await view.commit()
                with pytest.raises(WorkflowRunError) as late:
                    await rival
                assert late.value.code == "not_awaiting_tool_approval"
                await card.rollback()
        async with factory() as db:
            assert (await db.get(Approval, approval_id)).status == "approved"
            assert (await db.get(WorkflowRun, run_id)).status == "running"
        assert reruns == [run_id]
    finally:
        await engine.dispose()


@requires_postgres
@pytest.mark.parametrize("first", ["card", "approvals"])
def test_two_entrances_decide_once_without_a_deadlock(tmp_path, monkeypatch, first):
    reruns = []

    async def rerun(_db, run, *, actor_id):
        reruns.append(run.id)

    monkeypatch.setattr(run_engine, "rerun_current_node", rerun)
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_race(database.url, first, reruns))
