"""Concurrent HTTP-equivalent submissions against a migrated PostgreSQL database."""

import asyncio
from types import SimpleNamespace

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import User
from app.services.agent_chain import create_agent_chain_template, execute_agent_chain
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.support.model_policy_support import seed_workspace

pytestmark = requires_postgres


async def _race(url):
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    calls = []
    barrier = asyncio.Barrier(8)

    async def agent(*, session_id, **kwargs):
        calls.append(session_id)
        yield SimpleNamespace(role="assistant", content="done")

    async def submit():
        async with factory() as db:
            actor = await db.get(User, seeded.author.id)
            await barrier.wait()
            return await execute_agent_chain(
                db, current_user=actor, template_id=template["id"], session_factory=factory,
                idempotency_key="shared-request", run_agent_fn=agent,
            )

    try:
        async with factory() as db:
            seeded = await seed_workspace(db)
            template = await create_agent_chain_template(db, current_user=seeded.author, payload={
                "name": "Single dispatch", "project_id": seeded.project.id,
                "steps": [{"name": "write", "agent_type": "diagnosis"}],
            })
        results = await asyncio.wait_for(asyncio.gather(*(submit() for _ in range(8))), 15)
        assert len({row["id"] for row in results}) == 1
        assert any(row["status"] == "completed" for row in results)
        assert len(calls) == 1
    finally:
        await engine.dispose()


def test_concurrent_submissions_share_one_dispatch(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_race(database.url))
