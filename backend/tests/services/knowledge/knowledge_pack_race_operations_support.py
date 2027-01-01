"""The Knowledge Pack requests the race tests let compete. Each one resolves its person from the database first, as the
pack tools do. Holds no tests by design."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EngineeringKnowledgePack, EngineeringKnowledgePackVersion
from app.services.admin.engineering_knowledge.knowledge_pack_versions import (
    publish_engineering_knowledge_pack_version,
    reject_engineering_knowledge_pack_version,
)
from app.services.engineering_knowledge.archive_paths import default_engineering_knowledge_archive_base_path
from app.services.engineering_knowledge.pack_access import resolve_pack_actor
from app.services.engineering_knowledge.pack_builder_artifacts import _build_and_attach_evidence_artifacts
from app.services.engineering_knowledge.pack_draft_items import PackItemInput, save_pack_item
from app.services.engineering_knowledge.pack_drafts import PackDraftRequest, open_pack_draft
from app.services.engineering_knowledge.pack_submission import submit_pack_draft
from app.services.engineering_knowledge.source_ingestion import ingest_engineering_knowledge_source
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld
from tests.tools.misc.engineering_knowledge_pack_evidence_support import serve_sources

SEEDED_ITEM = "guidance"
CONTENT = "Review the Java 25 migration guidance and verify it against the official source evidence. " * 3
JAVA = {"source_versions": {"java": "21"}, "target_versions": {"java": "25"}}
SOURCE = {
    "source_key": "openjdk-java-25", "title": "OpenJDK 25", "source_type": "release_notes", "trust_tier": "official",
    "source_uri": "https://openjdk.org/projects/jdk/25/", "version_label": "25", "metadata": {"target_version": "25"},
}


def open_draft(person: str, *, name: str = "Race pack", **versions: dict[str, Any]) -> Operation:
    async def operation(db: AsyncSession) -> dict[str, Any]:
        request = PackDraftRequest(pack_name=name, stack_key="java", **versions)
        return await open_pack_draft(db, await resolve_pack_actor(db, person), request)

    return operation


def save_item(
    person: str, version_id: str, *, key: str = SEEDED_ITEM, content: str = CONTENT, facts: tuple[str, ...] = ()
) -> Operation:
    async def operation(db: AsyncSession) -> dict[str, Any]:
        entry = PackItemInput(
            item_key=key, title="Guidance", content=content, source_uri=SOURCE["source_uri"],
            triggers=["java 25"], version_scope={"java": "25"}, evidence_fact_ids=facts,
        )
        return await save_pack_item(db, await resolve_pack_actor(db, person), identifier=version_id, entry=entry)

    return operation


def submit(person: str, version_id: str) -> Operation:
    async def operation(db: AsyncSession) -> dict[str, Any]:
        actor = await resolve_pack_actor(db, person)
        return await submit_pack_draft(db, actor, identifier=version_id, minimum_items=1)

    return operation


def publish(admin: str, version_id: str) -> Operation:
    async def operation(db: AsyncSession) -> dict[str, Any]:
        return await publish_engineering_knowledge_pack_version(db, version_id=version_id, admin_id=admin)

    return operation


def reject(admin: str, version_id: str) -> Operation:
    async def operation(db: AsyncSession) -> dict[str, Any]:
        return await reject_engineering_knowledge_pack_version(db, version_id=version_id, admin_id=admin)

    return operation


def change_pack(**values: Any) -> Operation:
    async def operation(db: AsyncSession) -> None:
        await db.execute(update(EngineeringKnowledgePack).values(**values))

    return operation


async def seed_submittable_draft(world: PackWorld) -> str:
    # The owner's draft with one item that passes every quality gate, citing the facts of an archived source.
    opened = await world.commit(open_draft(world.owner, **JAVA))
    version_id = opened["pack_version_id"]
    facts = await world.commit(archive_evidence(version_id))
    await world.commit(save_item(world.owner, version_id, facts=facts))
    return version_id


def archive_evidence(version_id: str) -> Operation:
    # The build's own ingestion and ledger for one source; only the download is replaced. Answers the fact ids.
    async def operation(db: AsyncSession) -> tuple[str, ...]:
        version = await db.get(EngineeringKnowledgePackVersion, version_id)
        pack = await db.get(EngineeringKnowledgePack, version.pack_id)
        archive = default_engineering_knowledge_archive_base_path()
        with pytest.MonkeyPatch.context() as patch:
            serve_sources(patch)
            await ingest_engineering_knowledge_source(
                db, pack_version=version, pack_slug=pack.key, source_spec=SOURCE, archive_base_path=archive,
                allow_network=True,
            )
        ledger = await _build_and_attach_evidence_artifacts(
            db, pack_version=version, archive_base_path=archive, stack_key=pack.stack_key,
            target_versions=version.target_versions,
        )
        return tuple(fact["fact_id"] for fact in ledger)

    return operation


__all__ = [
    "CONTENT",
    "JAVA",
    "SEEDED_ITEM",
    "archive_evidence",
    "change_pack",
    "open_draft",
    "publish",
    "reject",
    "save_item",
    "seed_submittable_draft",
    "submit",
]
