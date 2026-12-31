"""Concurrent governance decisions must generate exactly one terminal audit row."""

import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Approval, PolicyDecisionLog
from app.services.workflow_runs.approvals import decide_pending_approval
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.knowledge_evidence_seed_support import seed_outsider


async def _race(url):
    engine = create_async_engine(url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            requester, reviewer, second = [await seed_outsider(db) for _ in range(3)]
            approval = Approval(requested_by=requester, action="review", status="pending")
            db.add(approval)
            await db.commit()

        async with factory() as first, factory() as other, factory() as observer:
            won = await decide_pending_approval(first, approval_id=approval.id, resolved_by=reviewer, status="approved")
            assert won is not None
            pid = await other.scalar(text("SELECT pg_backend_pid()"))
            contender = asyncio.create_task(decide_pending_approval(
                other, approval_id=approval.id, resolved_by=second, status="rejected"))
            try:
                async with asyncio.timeout(15):
                    while not await observer.scalar(text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": pid}):
                        assert not contender.done()
                        await asyncio.sleep(0.02)
            finally:
                await first.commit()
                lost = await contender
            assert lost is None
            await other.commit()
        async with factory() as db:
            stored = await db.get(Approval, approval.id)
            assert (stored.status, stored.approved_by) == ("approved", reviewer)
            rows = await db.scalars(select(PolicyDecisionLog.outcome).where(PolicyDecisionLog.approval_id == approval.id))
            assert sorted(rows.all()) == ["approved", "needs_approval"]
    finally:
        await engine.dispose()


@requires_postgres
def test_two_concurrent_decisions_commit_only_one_outcome(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_race(database.url))
