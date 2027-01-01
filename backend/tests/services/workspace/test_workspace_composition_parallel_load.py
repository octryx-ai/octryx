"""Several first loads of a Workspace's composition at the same time: all answer, and no other conflict is hidden."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import ControlPlaneRuntimeTarget, Project, WorkspaceCapabilityBinding, WorkspacePolicy
from app.services.workspace_composition import first_load
from app.services.workspace_composition.admin_api import load_workspace_composition
from app.services.workspace_composition.execution_view import get_workspace_execution_view
from app.services.workspace_models.store import read_models
from tests.conftest import shared_test_session_factory

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]

SEED = "seed_workspace_bundle_foundation"
SYNC = "sync_workspace_runtime_catalog_bindings"
LOADS = {
    "composition": lambda db, workspace_id: load_workspace_composition(db, workspace_id=workspace_id),
    "models": read_models,
    "execution-view": lambda db, workspace_id: get_workspace_execution_view(db, workspace_id=workspace_id),
}


async def _workspace(db, *, with_policy: bool) -> str:
    project = Project(id=str(uuid.uuid4()), name=f"parallel-{uuid.uuid4().hex[:8]}", config={})
    db.add(project)
    await db.flush()
    if with_policy:
        db.add(WorkspacePolicy(workspace_id=project.id))
    await db.commit()
    return project.id


async def _count(model, *where) -> int:
    async with shared_test_session_factory() as db:
        return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def _assert_complete(workspace_id: str) -> None:
    targets = await _count(ControlPlaneRuntimeTarget, ControlPlaneRuntimeTarget.is_active.is_(True))
    assert targets and await _count(WorkspacePolicy, WorkspacePolicy.workspace_id == workspace_id) == 1
    assert await _count(WorkspaceCapabilityBinding, WorkspaceCapabilityBinding.workspace_id == workspace_id) == targets


async def _load_and_commit(name: str, workspace_id: str):
    async with shared_test_session_factory() as session:
        answer = await LOADS[name](session, workspace_id)
        await session.commit()
        return answer


@pytest.mark.parametrize("with_policy", [False, True])
async def test_parallel_first_loads_all_answer(db, with_policy):
    workspace_id = await _workspace(db, with_policy=with_policy)
    assert all(await asyncio.gather(*(_load_and_commit(name, workspace_id) for name in [*LOADS] * 3)))
    await _assert_complete(workspace_id)


@pytest.mark.parametrize("name", LOADS)
@pytest.mark.parametrize("with_policy", [False, True])
async def test_a_load_completed_by_another_request_after_the_first_read_answers(db, monkeypatch, name, with_policy):
    workspace_id = await _workspace(db, with_policy=with_policy)
    lock, done = first_load.ensure_savepoint_transaction, []

    async def _after_the_other_request(session):
        if not done:
            done.append(True)
            await _load_and_commit("composition", workspace_id)
        await lock(session)

    monkeypatch.setattr(first_load, "ensure_savepoint_transaction", _after_the_other_request)
    assert await _load_and_commit(name, workspace_id) and done
    await _assert_complete(workspace_id)


@pytest.mark.parametrize("name", LOADS)
@pytest.mark.parametrize("write_name", [SEED, SYNC])
async def test_a_conflict_is_retried_and_keeps_the_callers_other_changes(db, monkeypatch, name, write_name):
    workspace_id = await _workspace(db, with_policy=write_name == SYNC)
    write, conflicts = getattr(first_load, write_name), []

    async def _conflicts_once(session, *, workspace_id):
        result = await write(session, workspace_id=workspace_id)
        if not conflicts:  # a real unique violation, after rows of its own
            conflicts.append(True)
            session.add_all([WorkspacePolicy(workspace_id=workspace_id), WorkspacePolicy(workspace_id=workspace_id)])
            await session.flush()
        return result

    monkeypatch.setattr(first_load, write_name, _conflicts_once)
    async with shared_test_session_factory() as session:
        (await session.get(Project, workspace_id)).description = "changed by the same request"
        assert await LOADS[name](session, workspace_id) and conflicts
        await session.commit()
    await _assert_complete(workspace_id)
    assert await _count(Project, Project.id == workspace_id, Project.description == "changed by the same request") == 1


@pytest.mark.parametrize("name", LOADS)
@pytest.mark.parametrize("write_name", [SEED, SYNC])
async def test_a_lasting_integrity_error_is_raised_and_leaves_the_session_usable(db, monkeypatch, name, write_name):
    async def _always_refused(*_args, **_kwargs):
        raise IntegrityError("INSERT", {}, Exception("not a parallel request"))

    workspace_id = await _workspace(db, with_policy=write_name == SYNC)
    monkeypatch.setattr(first_load, write_name, _always_refused)
    async with shared_test_session_factory() as session:
        (await session.get(Project, workspace_id)).description = "kept"
        with pytest.raises(IntegrityError, match="not a parallel request"):
            await LOADS[name](session, workspace_id)
        await session.commit()
    assert await _count(Project, Project.id == workspace_id, Project.description == "kept") == 1


async def test_a_conflict_in_the_callers_own_changes_is_raised_at_once(db, monkeypatch):
    workspace_id, taken = await _workspace(db, with_policy=False), await _workspace(db, with_policy=True)
    attempts = []

    async def _counted(*_args, **_kwargs):
        attempts.append(True)

    monkeypatch.setattr(first_load, SEED, _counted)
    async with shared_test_session_factory() as session:
        session.add(WorkspacePolicy(workspace_id=taken))
        with session.no_autoflush, pytest.raises(IntegrityError):
            await first_load.ensure_workspace_foundation(session, workspace_id=workspace_id)
    assert attempts == []
