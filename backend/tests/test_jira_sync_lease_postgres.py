from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bootstrap import seed_database
from app.db import core as db_core
from app.models import User, WorkItemSyncConfig
from app.services.secure_work.jira import jira_sync
from app.time_utils import utc_now
from tests.alembic_model_parity_support import migrated_database, requires_postgres

pytestmark = requires_postgres
# Without the fix the run waits for its own row lock until the client gives up: far longer than this.
HANG_SECONDS = 15.0


async def _sync(url: str, monkeypatch: pytest.MonkeyPatch, *, fails: bool) -> tuple[bool, object, object]:
    engine = create_async_engine(url)
    try:
        maker = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(db_core, "async_session_factory", maker)
        async with maker() as db:
            await seed_database(db)
            admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
            config = WorkItemSyncConfig(name="Desk", source_type="jira", created_by=admin.id, is_active=True)
            db.add(config)
            await db.commit()
            config_id = config.id

        async def run(db, *, config_id, **_kwargs):
            # What a real run writes to its configuration before it ends: the row stays locked until commit.
            (await db.get(WorkItemSyncConfig, config_id)).last_sync_at = utc_now()
            await db.flush()
            if fails:
                raise RuntimeError("the source broke")
            return {"sync_run": {"status": "completed", "summary": {"total_source": 1}}}

        monkeypatch.setattr(jira_sync, "_run_jira_sync", run)
        async with maker() as db:
            try:
                await asyncio.wait_for(jira_sync.run_jira_work_item_sync(
                    db, config_id=config_id, current_user=admin, payload={}, dry_run=False), HANG_SECONDS)
                finished = True
            except RuntimeError:
                finished = True
            except TimeoutError:
                finished = False
            await (db.commit() if not fails else db.rollback())
        async with maker() as db:
            row = await db.get(WorkItemSyncConfig, config_id)
            return finished, row.run_lease_until, row.last_sync_at
    finally:
        await engine.dispose()


def test_a_finished_sync_releases_its_lease_with_its_own_write_and_never_waits_on_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    with migrated_database("postgresql", tmp_path) as database:
        finished, lease, synced = asyncio.run(_sync(database.url, monkeypatch, fails=False))
    assert finished, "the sync waited on its own lock"
    assert lease is None and synced is not None


def test_a_failed_sync_never_waits_on_its_own_lock_to_release_the_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    with migrated_database("postgresql", tmp_path) as database:
        finished, _lease, synced = asyncio.run(_sync(database.url, monkeypatch, fails=True))
    assert finished, "the failed sync waited on its own lock"
    assert synced is None
