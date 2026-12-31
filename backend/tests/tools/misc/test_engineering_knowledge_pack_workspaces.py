"""An unpublished pack version stays in the Workspace it was drafted in; older drafts name none and stay their creator's."""

from __future__ import annotations

import dataclasses

import pytest
from sqlalchemy import select

from app.models import EngineeringKnowledgePackVersion, User
from app.services.data_access import Viewer, reset_viewer, set_viewer
from app.services.project.private_workspace import ensure_private_workspace
from app.tools.registry import execute_tool
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.tools.misc.engineering_knowledge_pack_evidence_support import (
    built_draft,
    cited_item,
    serve_sources,
    workspace_context,
)
from tests.tools.misc.engineering_knowledge_search_tools_support import (
    JAVA_PACK_KEY,
    _create_java_draft,
    _create_person,
    _create_published_java_pack,
)

pytestmark = pytest.mark.asyncio
JAVA = {"pack_name": "Java Spring migration pack", "stack_key": "java-spring",
        "source_versions": {"java": "21", "spring_boot": "3.4"},
        "target_versions": {"java": "25", "spring_boot": "4.0.3"}}


async def _origin(db, version_id: str) -> str | None:
    return await db.scalar(select(EngineeringKnowledgePackVersion.origin_workspace_id).where(
        EngineeringKnowledgePackVersion.id == version_id))


async def _seen(context, version_id: str) -> bool:
    read = await execute_tool("engineering_pack_get", {"pack_version_id": version_id}, context)
    found = await execute_tool("engineering_pack_search", {"status": "all", "quality_status": "all"}, context)
    listed = version_id in {pack["pack_version_id"] for pack in found["packs"]}
    assert listed is ("pack" in read)
    return listed


async def _assert_locked(context, version_id: str) -> None:
    assert not await _seen(context, version_id)
    added = await execute_tool("pack_draft_add_item", cited_item({"pack_version_id": version_id}), context)
    submitted = await execute_tool("pack_draft_finalize", {"pack_version_id": version_id}, context)
    assert added["reason"] == submitted["reason"] == "pack_version_not_found"


@pytest.mark.parametrize("status", ["draft", "pending_review", "rejected"])
async def test_the_creator_reaches_an_unpublished_version_only_in_its_own_workspace(db, tmp_path, status):
    owner, here, elsewhere = await _create_person(db), await seed_workspace(db), await seed_workspace(db)
    home = workspace_context(db, tmp_path, owner, here)
    opened = await execute_tool("pack_draft_create", JAVA, home)
    version = await db.get(EngineeringKnowledgePackVersion, opened["pack_version_id"])
    version.status = status
    await db.commit()
    assert version.origin_workspace_id == here and await _seen(home, version.id)
    for workspace in (elsewhere, None):
        context = workspace_context(db, tmp_path, owner, workspace)
        await _assert_locked(context, version.id)
        assert "error" in await execute_tool("engineering_pack_get", {}, context), "no unnamed read crosses either"


async def test_the_same_pack_opened_in_another_workspace_gets_its_own_version(db, tmp_path):
    owner, here, elsewhere = await _create_person(db), await seed_workspace(db), await seed_workspace(db)
    first = await execute_tool("pack_draft_create", JAVA, workspace_context(db, tmp_path, owner, here))
    second = await execute_tool("pack_draft_create", JAVA, workspace_context(db, tmp_path, owner, elsewhere))
    again = await execute_tool("pack_draft_create", JAVA, workspace_context(db, tmp_path, owner, here))
    assert second["pack_version_id"] != first["pack_version_id"] == again["pack_version_id"]
    assert await _origin(db, second["pack_version_id"]) == elsewhere


async def test_a_built_draft_and_its_facts_stay_in_the_workspace_of_the_build(db, tmp_path, monkeypatch):
    serve_sources(monkeypatch)
    owner, here, elsewhere = await _create_person(db), await seed_workspace(db), await seed_workspace(db)
    draft = await built_draft(workspace_context(db, tmp_path, owner, here))
    assert await _origin(db, draft["pack_version_id"]) == here
    other = workspace_context(db, tmp_path, owner, elsewhere)
    opened = await execute_tool("pack_draft_create", {"pack_name": "Other", "stack_key": "java"}, other)
    refused = await execute_tool(
        "pack_draft_add_item", cited_item(opened, draft["evidence_facts"][0]["fact_id"]), other)
    assert refused["reason"] == "evidence_fact_unknown"


async def test_an_older_draft_stays_with_its_creator_and_joins_the_workspace_of_its_first_change(db, tmp_path):
    owner, stranger = await _create_person(db), await _create_person(db)
    here, elsewhere = await seed_workspace(db), await seed_workspace(db)
    version = await _create_java_draft(db, owner_id=owner)
    await _assert_locked(workspace_context(db, tmp_path, stranger, here), version.id)
    home, other = (workspace_context(db, tmp_path, owner, workspace) for workspace in (here, elsewhere))
    assert await _seen(home, version.id) and await _seen(other, version.id)
    assert await _origin(db, version.id) is None, "reading binds nothing"

    added = await execute_tool("pack_draft_add_item", cited_item({"pack_version_id": version.id}), home)

    assert added["updated"] is False and await _origin(db, version.id) == here
    await _assert_locked(other, version.id)


async def test_a_refused_change_of_an_older_draft_binds_nothing(db, tmp_path):
    owner, here = await _create_person(db), await seed_workspace(db)
    version = await _create_java_draft(db, owner_id=owner)
    refused = await execute_tool("pack_draft_add_item", cited_item({"pack_version_id": version.id}, "invented"),
                                 workspace_context(db, tmp_path, owner, here))
    assert refused["reason"] == "evidence_fact_unknown" and await _origin(db, version.id) is None


async def test_a_workspace_bound_key_sees_neither_older_drafts_nor_other_workspaces(db, tmp_path):
    owner, here, elsewhere = await _create_person(db), await seed_workspace(db), await seed_workspace(db)
    older = await _create_java_draft(db, owner_id=owner)
    context = workspace_context(db, tmp_path, owner, elsewhere)
    opened = await execute_tool("pack_draft_create", {"pack_name": "Own", "stack_key": "java"}, context)
    await db.commit()
    token = set_viewer(Viewer(owner, workspace_id=here))
    try:
        for workspace in (here, elsewhere):
            bound = workspace_context(db, tmp_path, owner, workspace)
            await _assert_locked(bound, older.id)
            await _assert_locked(bound, opened["pack_version_id"])
    finally:
        reset_viewer(token)


async def test_an_admin_reads_a_foreign_private_draft_only_after_its_submission(db, tmp_path):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    private = (await ensure_private_workspace(db, await db.get(User, owner))).id
    shared = await seed_workspace(db)
    opened = await execute_tool("pack_draft_create", JAVA, workspace_context(db, tmp_path, owner, private))
    await db.commit()
    context = workspace_context(db, tmp_path, admin, shared)
    await _assert_locked(context, opened["pack_version_id"])
    version = await db.get(EngineeringKnowledgePackVersion, opened["pack_version_id"])
    version.status = "pending_review"
    await db.commit()
    assert await _seen(context, version.id)


async def test_an_ambiguous_workspace_writes_nothing_and_still_reads_published_packs(db, tmp_path):
    owner, here, elsewhere = await _create_person(db), await seed_workspace(db), await seed_workspace(db)
    published = await _create_published_java_pack(db, owner_id=owner)
    context = dataclasses.replace(workspace_context(db, tmp_path, owner), project_ids=[here, elsewhere])
    for tool, arguments in (("pack_draft_create", JAVA), ("build_engineering_knowledge_pack", JAVA),
                            ("pack_draft_finalize", {"pack_key": JAVA_PACK_KEY}),
                            ("pack_draft_add_item", cited_item({"pack_version_id": published.id}))):
        refused = await execute_tool(tool, arguments, context)
        assert (refused["state"], refused["reason"]) == ("needs_clarification", "workspace_ambiguous"), tool
    assert await _seen(context, published.id)


async def test_a_published_version_stays_platform_wide_whatever_its_workspace(db, tmp_path):
    owner, reader = await _create_person(db), await _create_person(db)
    here, elsewhere = await seed_workspace(db), await seed_workspace(db)
    version = await _create_published_java_pack(db, owner_id=owner)
    for origin in (None, here):
        version.origin_workspace_id = origin
        await db.commit()
        for person, workspace in ((owner, here), (reader, elsewhere), (reader, None)):
            context = workspace_context(db, tmp_path, person, workspace)
            assert await _seen(context, version.id)
            read = await execute_tool("engineering_pack_get", {"pack_version_id": version.id}, context)
            assert "evidence_facts" not in read["pack"], "the answer for a published pack is unchanged"
