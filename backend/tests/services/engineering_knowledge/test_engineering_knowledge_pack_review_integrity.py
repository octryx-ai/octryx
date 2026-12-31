"""An approval covers exactly the submitted content, and neither a build nor a race takes over a foreign pack."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import EngineeringKnowledgePackItem, EngineeringKnowledgePackVersion
from app.services.admin.engineering_knowledge.knowledge_pack_versions import (
    publish_engineering_knowledge_pack_version,
    reject_engineering_knowledge_pack_version,
)
from app.services.engineering_knowledge import (
    build_engineering_knowledge_pack_draft,
    pack_build_request_from_fields,
    pack_drafts,
)
from app.services.engineering_knowledge.pack_access import PackAccessError, PackActor, resolve_pack_actor
from app.services.engineering_knowledge.pack_drafts import PackDraftRequest, open_pack_draft
from app.tools.registry import execute_tool
from tests.tools.misc.engineering_knowledge_pack_evidence_support import (
    CONTENT,
    VERSIONS,
    cited_item,
    serve_sources,
    submitted_pack,
)
from tests.tools.misc.engineering_knowledge_search_tools_support import _context, _create_java_draft, _create_person

pytestmark = pytest.mark.asyncio


async def _submitted(db, tmp_path, monkeypatch, owner: str) -> EngineeringKnowledgePackVersion:
    serve_sources(monkeypatch)
    version_id = await submitted_pack(_context(db, tmp_path, owner))
    await db.commit()
    return await db.get(EngineeringKnowledgePackVersion, version_id)


async def test_submitted_content_is_frozen_and_published_as_reviewed(db, tmp_path, monkeypatch):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    version = await _submitted(db, tmp_path, monkeypatch, owner)
    changed = await execute_tool(
        "pack_draft_add_item", cited_item({"pack_version_id": version.id}, content=CONTENT + "Changed."),
        _context(db, tmp_path, owner))
    assert changed["reason"] == "pack_version_not_editable"

    published = await publish_engineering_knowledge_pack_version(db, version_id=version.id, admin_id=admin)

    assert published["status"] == "published"
    assert [item["content"] for item in published["items"]] == [CONTENT] * 6


async def test_a_stored_submission_edited_after_it_is_refused_and_can_be_rejected(db, tmp_path, monkeypatch):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    version = await _submitted(db, tmp_path, monkeypatch, owner)
    item = (await db.execute(select(EngineeringKnowledgePackItem).where(
        EngineeringKnowledgePackItem.pack_version_id == version.id).limit(1))).scalar_one()
    item.content, item.updated_at = "Edited later.", version.updated_at + timedelta(minutes=5)
    await db.commit()

    with pytest.raises(HTTPException) as refused:
        await publish_engineering_knowledge_pack_version(db, version_id=version.id, admin_id=admin)

    assert refused.value.status_code == 409
    rejected = await reject_engineering_knowledge_pack_version(db, version_id=version.id, admin_id=admin)
    assert rejected["status"] == "rejected"


async def test_a_draft_that_still_carries_a_passed_result_cannot_be_published(db):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    version = await _create_java_draft(db, owner_id=owner)
    version.quality_status = "passed"
    await db.commit()
    with pytest.raises(HTTPException) as refused:
        await publish_engineering_knowledge_pack_version(db, version_id=version.id, admin_id=admin)
    assert refused.value.status_code == 400 and "pending-review" in refused.value.detail


@pytest.mark.parametrize("caller, code", [
    ("other", "pack_not_owned"), ("nobody", "identity_not_verified"), ("owner", None), ("admin", None),
])
async def test_a_build_adds_a_version_only_to_a_pack_its_requester_may_change(db, tmp_path, caller, code):
    people = {"owner": await _create_person(db), "other": await _create_person(db),
              "admin": await _create_person(db, admin=True), "nobody": None}

    async def build(person: str):
        return await build_engineering_knowledge_pack_draft(
            db, request=pack_build_request_from_fields(VERSIONS), trigger="agent_tool",
            archive_base_path=tmp_path / "archive", created_by_user_id=people[person])

    first = await build("owner")
    second = await build(caller)

    versions = await db.scalar(select(func.count(EngineeringKnowledgePackVersion.id)).where(
        EngineeringKnowledgePackVersion.pack_id == first.pack.id))
    if code is None:
        assert (second.pack_version.version, versions) == (2, 2)
        return
    assert second.pack is None and second.build_run.status == "blocked"
    assert [blocker["code"] for blocker in second.blockers] == [code]
    assert versions == 1


async def test_the_build_tool_reads_no_archived_evidence_of_other_packs(db, tmp_path, monkeypatch):
    archive, workspace = tmp_path / "archive", tmp_path / "workspace"
    foreign = archive / "engineering-knowledge" / "foreign" / "content.md"
    foreign.parent.mkdir(parents=True)
    workspace.mkdir()
    foreign.write_text("unpublished evidence", encoding="utf-8")
    monkeypatch.setattr(
        "app.tools.knowledge_impl._engineering_knowledge_tools.default_engineering_knowledge_archive_base_path",
        lambda: archive,
    )
    result = await execute_tool(
        "build_engineering_knowledge_pack",
        {**VERSIONS, "source_overrides": {"openjdk-jdk-25-project": str(foreign)}, "allow_network": False},
        _context(db, workspace, await _create_person(db)),
    )
    assert "must stay inside an allowed root" in result["error"]


async def test_a_key_taken_by_a_parallel_request_is_judged_instead_of_taken_over(db, monkeypatch):
    first, second = await _create_person(db), await _create_person(db)
    request = PackDraftRequest(pack_name="Own", stack_key="java", **VERSIONS)
    await open_pack_draft(db, await resolve_pack_actor(db, first), request)
    await db.commit()
    read, calls = pack_drafts._locked_pack, []

    async def unseen_at_first(session, key):
        calls.append(key)
        return None if len(calls) == 1 else await read(session, key)

    monkeypatch.setattr(pack_drafts, "_locked_pack", unseen_at_first)
    with pytest.raises(PackAccessError) as refused:
        await open_pack_draft(db, PackActor(second), request)
    assert refused.value.reason == "pack_not_owned" and len(calls) == 2
    assert await db.scalar(select(func.count(EngineeringKnowledgePackVersion.id)).where(
        EngineeringKnowledgePackVersion.created_by_user_id == second)) == 0
