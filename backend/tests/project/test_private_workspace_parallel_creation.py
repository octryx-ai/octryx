"""Two requests creating the same person's private Workspace end with one, complete from its first commit on."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import AuditLog, Project, User, UserProject
from app.services.project import private_workspace
from app.services.project.private_workspace import ensure_private_workspace
from tests.conftest import shared_test_session_factory
from tests.devices.device_support import user_named


async def _count(db, model, *where) -> int:
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


@pytest.mark.asyncio
@pytest.mark.committed_db
async def test_the_loser_of_a_parallel_creation_gets_the_winners_complete_workspace(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "knowledge_default_data_classification", "internal")
    user_id = (await user_named(db, "parallel-person")).id
    await db.commit()
    create, won = private_workspace._create, []

    async def _created_after_the_other_request(session, user, name):
        # The other request commits after this one found no Workspace and before it inserts its own.
        if not won:
            async with shared_test_session_factory() as other:
                won.append((await create(other, await other.get(User, user_id), name)).id)
                await other.commit()
        return await create(session, user, name)

    monkeypatch.setattr(private_workspace, "_create", _created_after_the_other_request)
    async with shared_test_session_factory() as session:
        user = await session.get(User, user_id)
        await session.commit()  # no open read snapshot: SQLite then answers with the name conflict, like PostgreSQL
        monkeypatch.setattr(private_workspace, "owned_private_workspace", _first_read_misses(session))
        workspace = await ensure_private_workspace(session, user)
        await session.commit()
        assert workspace.id == won[0]
        assert workspace.config["data_policy"]["classification"] == "internal"
        assert workspace.config["model_policy"]["allow_all_admitted_aliases"] is True

    async with shared_test_session_factory() as check:
        assert await _count(check, Project, Project.owner_user_id == user_id) == 1
        assert await _count(check, UserProject, UserProject.user_id == user_id) == 1
        assert await _count(check, AuditLog, AuditLog.user_id == user_id,
                            AuditLog.action == "admin.workspace.models_updated") == 1


@pytest.mark.asyncio
@pytest.mark.committed_db
async def test_a_request_that_rolls_back_leaves_no_workspace(db):
    user_id = (await user_named(db, "rolled-back-person")).id
    await db.commit()
    async with shared_test_session_factory() as session:
        await ensure_private_workspace(session, await session.get(User, user_id))
        await session.rollback()
    async with shared_test_session_factory() as check:
        assert await _count(check, Project, Project.owner_user_id == user_id) == 0
        assert await _count(check, AuditLog, AuditLog.user_id == user_id) == 0


def _first_read_misses(session):
    read, seen = private_workspace.owned_private_workspace, []

    async def _read(db, user_id):
        found = await read(db, user_id)
        if db is session and not seen:
            seen.append(True)
            await session.commit()
        return found

    return _read
