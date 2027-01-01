"""A Knowledge Pack deletion on PostgreSQL in turn with a revocation, a publication, an assignment and a new draft."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (
    EngineeringKnowledgePackAssignment,
    EngineeringKnowledgePackVersion,
    EngineeringKnowledgeRetrievalIndex,
)
from tests.alembic_model_parity_support import requires_postgres
from tests.services.knowledge.knowledge_pack_deletion_support import (
    REVOKED,
    assert_nothing_left,
    assign,
    count,
    delete_pack,
    published_pack,
    revoke,
    submitted_pack,
)
from tests.services.knowledge.knowledge_pack_race_operations_support import (
    JAVA,
    change_pack,
    open_draft,
    publish,
    submit,
)
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld, pack_lab, race

pytestmark = requires_postgres
ENDINGS = pytest.mark.parametrize("commit", [True, False], ids=["commit", "rollback"])


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    with pack_lab("postgresql", tmp_path_factory.mktemp("pack-deletion-races")) as opened:
        yield opened


def _uncommitted(operation: Operation) -> Operation:
    # The admin services commit themselves; a race holds their transaction open at exactly that point.
    async def held_open(db):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(db, "commit", db.flush)
            return await operation(db)

    return held_open


@REVOKED
@pytest.mark.parametrize("held_row", ["pack", "version"])
def test_a_waiting_deletion_loses_a_right_revoked_meanwhile(lab, held_row, revoked):
    async def scenario(world: PackWorld) -> None:
        opened = await world.commit(open_draft(world.admin, **JAVA))
        # A pack change holds only the pack row, a submission only the version row.
        first = change_pack(description="held") if held_row == "pack" else submit(world.admin, opened["pack_version_id"])
        _, (answer,) = await race(
            world, first, delete_pack(world.admin, opened["pack_id"]), commit=False,
            meanwhile=revoke(world.admin, revoked),
        )

        assert isinstance(answer, HTTPException) and answer.status_code == 403, answer
        assert await world.versions() == [(1, "draft", world.admin)]

    lab.run(scenario)


@ENDINGS
def test_a_publication_inserts_its_index_while_a_deletion_waits(lab, commit):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await submitted_pack(world)
        publisher = []

        async def lock_version(db) -> None:
            publisher.append(db)
            version = EngineeringKnowledgePackVersion
            await db.execute(select(version.id).where(version.id == version_id).with_for_update())

        async def publish_behind_the_deletion(_db) -> None:
            # The deletion holds the pack by now; the index rows inserted here refer to that pack.
            (db,) = publisher
            await _uncommitted(publish(world.admin, version_id))(db)
            assert await db.scalar(select(func.count()).select_from(EngineeringKnowledgeRetrievalIndex)) > 0

        _, (answer,) = await race(
            world, lock_version, delete_pack(world.admin, pack_id), commit=commit,
            meanwhile=publish_behind_the_deletion,
        )

        assert not isinstance(answer, Exception), answer
        assert answer["deleted"] is True
        await assert_nothing_left(world)

    lab.run(scenario)


@ENDINGS
def test_a_publication_waits_for_a_deletion(lab, commit):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await submitted_pack(world)
        _, (answer,) = await race(
            world, _uncommitted(delete_pack(world.admin, pack_id)), publish(world.admin, version_id), commit=commit
        )

        if commit:
            assert isinstance(answer, HTTPException) and answer.status_code == 404, answer
            await assert_nothing_left(world)
        else:
            assert answer["status"] == "published"
            assert await count(world, EngineeringKnowledgeRetrievalIndex) > 0

    lab.run(scenario)


@ENDINGS
@pytest.mark.parametrize("known", [False, True], ids=["new", "reactivated"])
def test_a_deletion_is_judged_by_the_assignment_it_waited_for(lab, known, commit):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        if known:
            await world.commit(assign(world.admin, version_id, "inactive"))
        _, (answer,) = await race(
            world, _uncommitted(assign(world.admin, version_id)), delete_pack(world.admin, pack_id), commit=commit
        )

        if commit:
            assert isinstance(answer, HTTPException) and answer.status_code == 400, answer
            assert await count(world, EngineeringKnowledgePackAssignment) == 1
        else:
            assert answer["deleted"] is True
            await assert_nothing_left(world)

    lab.run(scenario)


def test_an_assignment_waiting_for_a_deletion_finds_no_version(lab):
    async def scenario(world: PackWorld) -> None:
        pack_id, version_id = await published_pack(world)
        _, (answer,) = await race(
            world, _uncommitted(delete_pack(world.admin, pack_id)), assign(world.admin, version_id), commit=True
        )

        assert isinstance(answer, HTTPException) and answer.status_code == 404, answer
        await assert_nothing_left(world)

    lab.run(scenario)


def test_a_new_draft_waiting_for_a_deletion_opens_a_new_pack(lab):
    async def scenario(world: PackWorld) -> None:
        opened = await world.commit(open_draft(world.owner, **JAVA))
        _, (answer,) = await race(
            world, _uncommitted(delete_pack(world.admin, opened["pack_id"])), open_draft(world.owner, **JAVA),
            commit=True,
        )

        assert answer["pack_id"] != opened["pack_id"] and answer["version"] == 1
        assert await world.packs() == [(answer["pack_id"], world.owner)]

    lab.run(scenario)
