"""Who may take over, change, submit and read an Engineering Knowledge Pack: its verified creator or an admin."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import EngineeringKnowledgePack, EngineeringKnowledgePackItem, EngineeringKnowledgePackVersion, User
from app.services.data_access import Viewer, reset_viewer, set_viewer
from app.tools.registry import execute_tool
from tests.tools.misc.engineering_knowledge_search_tools_support import (
    JAVA_PACK_KEY,
    _context,
    _create_java_draft,
    _create_person,
    _create_published_java_pack,
)

pytestmark = pytest.mark.asyncio
JAVA = {"pack_name": "Java Spring migration pack", "stack_key": "java-spring",
        "source_versions": {"java": "21", "spring_boot": "3.4"},
        "target_versions": {"java": "25", "spring_boot": "4.0.3"},
        "research_sources": [{"url": "https://openjdk.org/projects/jdk/25/"}]}
CONTENT = "Java 25 migration guidance must be backed by official source evidence. " * 3


def _item(version_id: str, key: str = "added") -> dict:
    return {"pack_version_id": version_id, "item_key": key, "title": "Added", "content": CONTENT,
            "source_uri": "https://openjdk.org/projects/jdk/25/"}


async def _count(db, model) -> int:
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def _version(db, version_id: str) -> EngineeringKnowledgePackVersion:
    return await db.get(EngineeringKnowledgePackVersion, version_id, populate_existing=True)


async def _second_draft(db, version, owner: str) -> EngineeringKnowledgePackVersion:
    draft = EngineeringKnowledgePackVersion(pack_id=version.pack_id, version=2, status="draft",
                                            target_versions=version.target_versions, created_by_user_id=owner)
    db.add(draft)
    await db.commit()
    return draft


@pytest.mark.parametrize("status", ["draft", "pending_review", "published", "rejected"])
@pytest.mark.parametrize("ownerless", [False, True], ids=["foreign", "ownerless"])
async def test_create_never_takes_over_a_pack_of_somebody_else(db, tmp_path, status, ownerless):
    owner, other = await _create_person(db), await _create_person(db)
    version = await _create_java_draft(db, owner_id=None if ownerless else owner)
    version.status = status
    await db.commit()
    before = await _count(db, EngineeringKnowledgePackVersion)

    result = await execute_tool("pack_draft_create", JAVA, _context(db, tmp_path, other))

    assert (result.get("state"), result.get("reason")) == ("denied", "pack_not_owned"), result
    assert version.id not in str(result) and owner not in str(result)
    assert await _count(db, EngineeringKnowledgePackVersion) == before
    await db.refresh(version, ["sources"])
    assert len(version.sources) == 1


async def test_the_creator_reuses_only_a_draft_and_a_submitted_version_gets_a_successor(db, tmp_path):
    owner = await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    context = _context(db, tmp_path, owner)
    assert (await execute_tool("pack_draft_create", JAVA, context))["pack_version_id"] == version.id
    version.status = "pending_review"
    await db.commit()

    created = await execute_tool("pack_draft_create", JAVA, context)

    assert created["pack_version_id"] != version.id and created["version"] == 2
    assert (await _version(db, version.id)).status == "pending_review"


async def test_an_admin_opens_a_version_of_their_own_instead_of_reusing_a_foreign_draft(db, tmp_path):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    version = await _create_java_draft(db, owner_id=owner)

    created = await execute_tool("pack_draft_create", JAVA, _context(db, tmp_path, admin))

    assert created["pack_id"] == version.pack_id and created["pack_version_id"] != version.id
    refused = await execute_tool("pack_draft_add_item", _item(created["pack_version_id"]),
                                 _context(db, tmp_path, owner))
    assert refused["reason"] == "pack_version_not_found"


async def test_a_draft_left_in_a_foreign_pack_by_an_earlier_takeover_is_readable_but_frozen(db, tmp_path):
    owner, other = await _create_person(db), await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    taken = await _second_draft(db, version, other)
    context = _context(db, tmp_path, other)
    refused = await execute_tool("pack_draft_add_item", _item(taken.id), context)
    assert refused["reason"] == "pack_not_owned"
    read = await execute_tool("engineering_pack_get", {"pack_version_id": taken.id}, context)
    assert read["pack"]["pack_version_id"] == taken.id


@pytest.mark.parametrize("identifier", ["version id", JAVA_PACK_KEY, "java-25"])
async def test_a_foreign_draft_is_unknown_to_other_people(db, tmp_path, identifier):
    owner, other = await _create_person(db), await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    name = version.id if identifier == "version id" else identifier
    context = _context(db, tmp_path, other)

    added = await execute_tool("pack_draft_add_item", _item(name), context)
    submitted = await execute_tool("pack_draft_finalize", {"pack_version_id": name}, context)
    read = await execute_tool("engineering_pack_get", {"pack_key": name}, context)
    found = await execute_tool("engineering_pack_search", {"status": "all", "quality_status": "all"}, context)

    assert added["reason"] == submitted["reason"] == "pack_version_not_found"
    assert "not found" in read["error"] and "pack" not in read
    assert version.id not in {pack["pack_version_id"] for pack in found["packs"]}
    assert await _count(db, EngineeringKnowledgePackItem) == 1


async def test_reading_without_a_name_returns_only_the_callers_own_open_version(db, tmp_path):
    owner, other = await _create_person(db), await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    assert "error" in await execute_tool("engineering_pack_get", {}, _context(db, tmp_path, other))
    own = await execute_tool("engineering_pack_get", {}, _context(db, tmp_path, owner))
    assert own["pack"]["pack_version_id"] == version.id


@pytest.mark.parametrize("status", ["pending_review", "published", "rejected"])
async def test_a_version_that_left_the_draft_state_is_frozen_for_creator_and_admin(db, tmp_path, status):
    owner, admin = await _create_person(db), await _create_person(db, admin=True)
    version = await _create_java_draft(db, owner_id=owner)
    version.status, version.quality_status = status, "passed"
    await db.commit()
    for person in (owner, admin):
        for tool, arguments in (("pack_draft_add_item", _item(version.id)),
                                ("pack_draft_finalize", {"pack_version_id": version.id})):
            refused = await execute_tool(tool, arguments, _context(db, tmp_path, person))
            assert refused.get("reason") == "pack_version_not_editable", (tool, refused)
    assert await _count(db, EngineeringKnowledgePackItem) == 1
    stored = await _version(db, version.id)
    assert (stored.status, stored.quality_status) == (status, "passed")


async def test_a_change_drops_the_quality_result_of_the_older_content(db, tmp_path):
    owner = await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    version.quality_status, version.quality_report = "passed", {"passed": True, "blockers": []}
    await db.commit()

    result = await execute_tool("pack_draft_add_item", _item(version.id), _context(db, tmp_path, owner))

    assert result["updated"] is False
    stored = await _version(db, version.id)
    assert (stored.quality_status, stored.quality_report) == ("pending", {})


async def test_an_admin_may_change_and_submit_an_ownerless_draft(db, tmp_path):
    admin = await _create_person(db, admin=True)
    version = await _create_java_draft(db, owner_id=None)
    context = _context(db, tmp_path, admin)
    assert (await execute_tool("pack_draft_add_item", _item(version.id), context))["updated"] is False
    submitted = await execute_tool("pack_draft_finalize", {"pack_version_id": version.id}, context)
    assert submitted["quality_status"] == "blocked"


async def test_a_workspace_bound_key_does_not_carry_the_admin_right_over_global_packs(db, tmp_path):
    admin, owner = await _create_person(db, admin=True), await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    token = set_viewer(Viewer(admin, workspace_id="some-workspace"))
    try:
        refused = await execute_tool("pack_draft_add_item", _item(version.id), _context(db, tmp_path, admin))
    finally:
        reset_viewer(token)
    assert refused.get("reason") == "pack_version_not_found"


@pytest.mark.parametrize("caller", ["", "system", "inactive"])
async def test_an_unverified_identity_creates_and_changes_nothing(db, tmp_path, caller):
    owner = await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    if caller == "inactive":
        (await db.get(User, owner)).is_active = False
        await db.commit()
        caller = owner
    context = _context(db, tmp_path, caller)
    before = await _count(db, EngineeringKnowledgePack)

    added = await execute_tool("pack_draft_add_item", _item(version.id), context)
    created = await execute_tool("pack_draft_create", {**JAVA, "source_versions": {"java": "17"}}, context)

    assert created.get("reason") == added.get("reason") == "identity_not_verified"
    assert await _count(db, EngineeringKnowledgePack) == before


async def test_a_name_that_matches_several_own_drafts_is_not_guessed(db, tmp_path):
    owner = await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    second = await _second_draft(db, version, owner)

    result = await execute_tool("pack_draft_finalize", {"pack_key": "java-25"}, _context(db, tmp_path, owner))

    assert (result.get("state"), result.get("reason")) == ("needs_clarification", "pack_version_ambiguous")
    assert version.id in result["error"] and second.id in result["error"]


async def test_a_retired_pack_takes_no_new_draft_and_no_change(db, tmp_path):
    owner = await _create_person(db)
    version = await _create_java_draft(db, owner_id=owner)
    (await db.get(EngineeringKnowledgePack, version.pack_id)).is_active = False
    await db.commit()
    context = _context(db, tmp_path, owner)
    created = await execute_tool("pack_draft_create", JAVA, context)
    added = await execute_tool("pack_draft_add_item", _item(version.id), context)
    assert created.get("reason") == added.get("reason") == "pack_not_active"


async def test_a_pack_key_too_long_for_its_own_archive_folder_is_refused(db, tmp_path):
    owner = await _create_person(db)
    result = await execute_tool("pack_draft_create", {"pack_name": "x" * 121, "stack_key": "other"},
                                _context(db, tmp_path, owner))
    assert result.get("reason") == "pack_key_too_long"


async def test_a_published_pack_stays_readable_for_everybody(db, tmp_path):
    owner, other = await _create_person(db), await _create_person(db)
    version = await _create_published_java_pack(db, owner_id=owner)
    await _second_draft(db, version, owner)
    for name in (JAVA_PACK_KEY, "java-25"):
        read = await execute_tool("engineering_pack_get", {"pack_key": name}, _context(db, tmp_path, other))
        assert read["pack"]["pack_version_id"] == version.id
    refused = await execute_tool("pack_draft_add_item", _item(version.id), _context(db, tmp_path, other))
    assert refused["reason"] == "pack_version_not_editable"
