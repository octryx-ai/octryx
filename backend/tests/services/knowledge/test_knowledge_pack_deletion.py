"""An admin deletes a Knowledge Pack with a right that still exists, and together with its retrieval index rows."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import EngineeringKnowledgePackAssignment, EngineeringKnowledgeRetrievalIndex
from app.services.admin.engineering_knowledge import knowledge_packs
from tests.alembic_model_parity_support import DIALECTS
from tests.services.knowledge.knowledge_pack_deletion_support import (
    REVOKED,
    assert_nothing_left,
    assign,
    count,
    delete_pack,
    published_pack,
    revoke,
)
from tests.services.knowledge.knowledge_pack_race_operations_support import JAVA, open_draft
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld, pack_lab


@pytest.fixture(scope="module", params=DIALECTS)
def lab(request, tmp_path_factory):
    with pack_lab(request.param, tmp_path_factory.mktemp("pack-deletion")) as opened:
        yield opened


def _with_foreign_keys(operation: Operation) -> Operation:
    # PostgreSQL always checks foreign keys; SQLite only on a connection that asks for it.
    async def checked(db):
        if db.bind.dialect.name == "sqlite":
            await db.execute(text("PRAGMA foreign_keys=ON"))
            assert await db.scalar(text("PRAGMA foreign_keys")) == 1
        return await operation(db)

    return checked


@pytest.mark.parametrize("assigned", [False, True], ids=["unassigned", "inactive-assignment"])
def test_a_published_pack_is_deleted_with_its_index(lab, assigned):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        if assigned:
            await world.commit(assign(world.admin, version_id, "inactive"))

        deleted = await world.commit(_with_foreign_keys(delete_pack(world.admin, pack_id)))

        assert deleted["deleted"] is True
        await assert_nothing_left(world)
        assert await count(world, EngineeringKnowledgePackAssignment) == 0

    lab.run(scenario)


def test_the_database_refuses_a_deletion_that_leaves_the_index(lab, monkeypatch):
    # Proves the test above: without the index deletion the foreign keys stop the request.
    async def keep_index(_db, *, pack_version_id: str) -> None:
        assert pack_version_id

    monkeypatch.setattr(knowledge_packs, "deactivate_engineering_knowledge_retrieval_index", keep_index)

    async def scenario(world: PackWorld) -> None:
        pack_id, _ = await published_pack(world)
        with pytest.raises(IntegrityError):
            await world.commit(_with_foreign_keys(delete_pack(world.admin, pack_id)))
        assert await world.versions() == [(1, "published", world.owner)]

    lab.run(scenario)


def test_an_actively_assigned_pack_keeps_its_index(lab):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        await world.commit(assign(world.admin, version_id))
        indexed = await count(world, EngineeringKnowledgeRetrievalIndex)

        with pytest.raises(HTTPException) as refused:
            await world.commit(delete_pack(world.admin, pack_id))

        assert refused.value.status_code == 400
        assert await count(world, EngineeringKnowledgeRetrievalIndex) == indexed
        assert await world.versions() == [(1, "published", world.owner)]

    lab.run(scenario)


@REVOKED
def test_a_former_admin_deletes_not_even_an_own_pack(lab, revoked):
    async def scenario(world: PackWorld) -> None:
        # Every version is the former admin's own and without a Workspace, as a panel build leaves it.
        opened = await world.commit(open_draft(world.admin, **JAVA))
        await world.commit(revoke(world.admin, revoked))

        with pytest.raises(HTTPException) as refused:
            await world.commit(delete_pack(world.admin, opened["pack_id"]))

        assert refused.value.status_code == 403
        assert await world.versions() == [(1, "draft", world.admin)]

    lab.run(scenario)


@REVOKED
def test_a_former_admin_assigns_nothing(lab, revoked):
    async def scenario(world: PackWorld) -> None:
        _, version_id = await published_pack(world)
        await world.commit(revoke(world.admin, revoked))

        with pytest.raises(HTTPException) as refused:
            await world.commit(assign(world.admin, version_id))

        assert refused.value.status_code == 403
        assert await count(world, EngineeringKnowledgePackAssignment) == 0

    lab.run(scenario)
