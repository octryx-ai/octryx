"""A pack stays assigned to a Workspace that became private later: its deletion is refused or takes the assignment along,
and neither answer tells the admin which Workspace that is."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text, update

from app.data_viewer import as_viewer
from app.models import EngineeringKnowledgePackAssignment, EngineeringKnowledgeRetrievalIndex, Project
from app.services.admin.engineering_knowledge.knowledge_pack_versions import assign_engineering_knowledge_pack_version
from app.services.admin.engineering_knowledge.knowledge_packs import get_engineering_knowledge_pack
from tests.alembic_model_parity_support import DIALECTS
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.knowledge.knowledge_pack_deletion_support import (
    assert_nothing_left,
    assign,
    count,
    delete_pack,
    published_pack,
)
from tests.services.knowledge.knowledge_pack_race_operations_support import open_draft
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld, pack_lab


@pytest.fixture(scope="module", params=DIALECTS)
def lab(request, tmp_path_factory):
    with pack_lab(request.param, tmp_path_factory.mktemp("pack-deletion-private")) as opened:
        yield opened


def _as_admin(world: PackWorld, operation: Operation) -> Operation:
    # As a request runs: the admin is the viewer, and the database checks foreign keys.
    async def viewed(db):
        if db.bind.dialect.name == "sqlite":
            await db.execute(text("PRAGMA foreign_keys=ON"))
        with as_viewer(world.admin):
            return await operation(db)

    return viewed


async def _assign_then_hide(world: PackWorld, version_id: str, status: str) -> str:
    workspace_id = await world.commit(seed_workspace)
    payload = {"scope_type": "workspace", "workspace_id": workspace_id, "assignment_status": status}

    async def assign_workspace(db):
        return await assign_engineering_knowledge_pack_version(
            db, version_id=version_id, admin_id=world.admin, payload=payload
        )

    async def make_private(db):
        private = {"access_mode": "private", "owner_user_id": world.owner}
        await db.execute(update(Project).where(Project.id == workspace_id).values(**private))

    await world.commit(_as_admin(world, assign_workspace))
    await world.commit(make_private)
    return workspace_id


async def _statuses(world: PackWorld) -> list[str]:
    async with world.sessions() as db:
        return sorted(await db.scalars(select(EngineeringKnowledgePackAssignment.assignment_status)))


async def _refusal(world: PackWorld, pack_id: str) -> tuple[int, str]:
    with pytest.raises(HTTPException) as refused:
        await world.commit(_as_admin(world, delete_pack(world.admin, pack_id)))
    return refused.value.status_code, refused.value.detail


def test_an_active_assignment_of_a_now_private_workspace_keeps_the_pack(lab):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        workspace_id = await _assign_then_hide(world, version_id, "active")
        await world.commit(assign(world.admin, version_id, "inactive"))
        indexed = await count(world, EngineeringKnowledgeRetrievalIndex)

        async def read_pack(db):
            return await get_engineering_knowledge_pack(db, pack_id=pack_id, admin_id=world.admin)

        assert workspace_id not in str(await world.commit(_as_admin(world, read_pack)))
        hidden = await _refusal(world, pack_id)

        assert await _statuses(world) == ["active", "inactive"]
        assert await count(world, EngineeringKnowledgeRetrievalIndex) == indexed
        assert await world.versions() == [(1, "published", world.owner)]
        # The same answer as for an assignment the admin sees.
        await world.commit(assign(world.admin, version_id))
        assert hidden == await _refusal(world, pack_id)
        assert hidden[0] == 400

    lab.run(scenario)


def test_an_inactive_assignment_of_a_now_private_workspace_goes_with_the_pack(lab):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        workspace_id = await _assign_then_hide(world, version_id, "inactive")
        await world.commit(assign(world.admin, version_id, "inactive"))

        deleted = await world.commit(_as_admin(world, delete_pack(world.admin, pack_id)))

        assert deleted["deleted"] is True and workspace_id not in str(deleted)
        assert await _statuses(world) == []
        await assert_nothing_left(world)

    lab.run(scenario)


def test_a_hidden_assignment_of_another_pack_is_left_alone(lab):
    async def scenario(world: PackWorld) -> None:
        kept_pack, kept_version = await published_pack(world)
        await _assign_then_hide(world, kept_version, "inactive")

        other = await world.commit(open_draft(world.admin, target_versions={"java": "26"}))
        assert other["pack_id"] != kept_pack
        await world.commit(_as_admin(world, delete_pack(world.admin, other["pack_id"])))

        assert [pack_id for pack_id, _creator in await world.packs()] == [kept_pack]
        assert await _statuses(world) == ["inactive"]

    lab.run(scenario)
