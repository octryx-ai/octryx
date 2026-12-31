"""PostgreSQL distinguishes a plain read from an already flushed write."""

from sqlalchemy import select

from app.models import Project
from app.services.secure_work.tracker_read import release_for_read
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.knowledge_retention_postgres_support import postgres_sessions, requires_postgres


@requires_postgres
async def test_a_tracker_read_returns_the_connection_but_never_commits_a_flushed_write():
    engine, factory = postgres_sessions()
    try:
        async with factory() as db, factory() as observer:
            await db.scalar(select(Project.id).limit(1))
            assert db.in_transaction()
            await release_for_read(db)
            assert not db.in_transaction()
            key = await seed_workspace(db)
            await release_for_read(db)
            assert db.in_transaction()
            assert await observer.get(Project, key) is None
            await db.rollback()
            assert await db.get(Project, key) is None
    finally:
        await engine.dispose()
