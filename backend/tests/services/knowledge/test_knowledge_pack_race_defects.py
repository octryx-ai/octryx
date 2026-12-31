"""A rolled-back Knowledge Pack change leaves nothing behind: no pack, and every archived file as its row describes it."""

from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import select

from app.models import EngineeringKnowledgePackSource
from app.services.engineering_knowledge.archive_store import (
    archive_engineering_content,
    engineering_archive_filesystem_path,
    read_engineering_archive_bytes,
)
from app.services.engineering_knowledge.pack_access import PackAccessError
from tests.alembic_model_parity_support import DIALECTS
from tests.services.knowledge.knowledge_pack_race_operations_support import (
    CONTENT,
    JAVA,
    SEEDED_ITEM,
    archive_evidence,
    open_draft,
    save_item,
)
from tests.services.knowledge.knowledge_pack_race_support import PackWorld, held, pack_lab
from tests.tools.misc import engineering_knowledge_pack_evidence_support as evidence_support

EDITED = CONTENT + "Edited."


@pytest.fixture(scope="module", params=DIALECTS)
def lab(request, tmp_path_factory):
    with pack_lab(request.param, tmp_path_factory.mktemp("pack-rollbacks")) as opened:
        yield opened


async def _archive(world: PackWorld) -> tuple[EngineeringKnowledgePackSource, dict[str, bytes]]:
    async with world.sessions() as db:
        source = (await db.execute(select(EngineeringKnowledgePackSource))).scalar_one()
    paths = source.raw_archive_path, source.parsed_archive_path, source.evidence_archive_path
    files = {path: read_engineering_archive_bytes(path) for path in paths}
    assert hashlib.sha256(files[source.raw_archive_path]).hexdigest() == source.checksum
    return source, files


def test_a_rolled_back_first_draft_leaves_no_pack(lab):
    async def scenario(world: PackWorld) -> None:
        async with held(world, open_draft(world.owner, **JAVA)) as (holder, _):
            await holder.rollback()
        assert await world.packs() == [] and await world.versions() == []

        opened = await world.commit(open_draft(world.other, **JAVA))
        assert opened["version"] == 1
        assert [creator for _, creator in await world.packs()] == [world.other]

    lab.run(scenario)


def test_a_refused_draft_takes_its_new_pack_back(lab, monkeypatch):
    async def scenario(world: PackWorld) -> None:
        async def revoked(_db, _actor):
            raise PackAccessError("identity_not_verified", "revoked")

        monkeypatch.setattr("app.services.engineering_knowledge.pack_drafts.refresh_pack_actor", revoked)
        async with world.sessions() as db:
            with pytest.raises(PackAccessError):
                await open_draft(world.owner, **JAVA)(db)
            # The build tool records such a refusal and commits.
            await db.commit()
        assert await world.packs() == []

    lab.run(scenario)


@pytest.mark.parametrize("commit", [True, False], ids=["commit", "rollback"])
def test_an_edit_never_changes_the_files_archived_before_it(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = (await world.commit(open_draft(world.owner, **JAVA)))["pack_version_id"]
        await world.commit(save_item(world.owner, version_id))
        _, before = await _archive(world)
        async with held(world, save_item(world.owner, version_id, content=EDITED)) as (holder, _):
            await (holder.commit() if commit else holder.rollback())

        assert {path: read_engineering_archive_bytes(path) for path in before} == before
        source, _ = await _archive(world)
        assert (source.raw_archive_path in before) is not commit
        assert await world.items() == {SEEDED_ITEM: EDITED if commit else CONTENT}

    lab.run(scenario)


def test_a_rolled_back_build_leaves_the_archive_of_the_committed_one(lab, monkeypatch):
    async def scenario(world: PackWorld) -> None:
        version_id = (await world.commit(open_draft(world.owner, **JAVA)))["pack_version_id"]
        await world.commit(archive_evidence(version_id))
        source, before = await _archive(world)

        monkeypatch.setattr(evidence_support, "_PAGE", "# {key}\n\n- Another page about Java 25 language features.\n")
        async with held(world, archive_evidence(version_id)) as (holder, _):
            fetched = (await holder.execute(select(EngineeringKnowledgePackSource))).scalar_one()
            assert fetched.checksum != source.checksum
            await holder.rollback()

        assert (await _archive(world))[1] == before

    lab.run(scenario)


def test_the_same_content_keeps_its_path_and_a_damaged_file_is_restored(tmp_path):
    first = archive_engineering_content("pack/raw", "content.md", b"one", archive_base_path=tmp_path)
    second = archive_engineering_content("pack/raw", "content.md", b"two", archive_base_path=tmp_path)
    engineering_archive_filesystem_path(first, archive_base_path=tmp_path).write_bytes(b"torn")

    assert archive_engineering_content("pack/raw", "content.md", b"one", archive_base_path=tmp_path) == first
    assert first != second
    assert [read_engineering_archive_bytes(path, archive_base_path=tmp_path) for path in (first, second)] == [
        b"one", b"two",
    ]
    assert len([path for path in tmp_path.rglob("*") if path.is_file()]) == 2
