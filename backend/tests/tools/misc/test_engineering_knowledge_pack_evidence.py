"""Pack items cite Evidence Ledger facts through the tools: only facts of the same draft that its archive still proves."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import EngineeringKnowledgePackItem, EngineeringKnowledgePackSource, EngineeringKnowledgePackVersion
from app.services.engineering_knowledge.archive_store import (
    engineering_archive_filesystem_path,
    read_engineering_archive_text,
    write_engineering_archive_bytes,
)
from app.services.engineering_knowledge.pack_evidence import MAX_CITED_FACTS
from app.time_utils import utc_now
from app.tool_definitions.knowledge_packs import KNOWLEDGE_PACK_DEFINITIONS
from app.tools.registry import execute_tool
from tests.tools.misc.engineering_knowledge_pack_evidence_support import (
    built_draft,
    cite_every_item,
    cited_item,
    serve_sources,
    workspace_context,
)
from tests.tools.misc.engineering_knowledge_search_tools_support import _create_java_draft, _create_person

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def owner(db, monkeypatch, tmp_path) -> str:
    serve_sources(monkeypatch)
    _archive_in(monkeypatch, tmp_path / "data")
    return await _create_person(db)


def _archive_in(monkeypatch, folder) -> None:
    monkeypatch.setattr(get_settings(), "artifact_store_dir", str(folder / "artifacts"))


async def _source(db, draft: dict, fact: dict) -> EngineeringKnowledgePackSource:
    return (await db.execute(select(EngineeringKnowledgePackSource).where(
        EngineeringKnowledgePackSource.pack_version_id == draft["pack_version_id"],
        EngineeringKnowledgePackSource.source_uri == fact["source_uri"]))).scalar_one()


async def _finalize(context, draft: dict) -> dict:
    return await execute_tool("pack_draft_finalize", {"pack_version_id": draft["pack_version_id"]}, context)


async def _age_record(db, source: EngineeringKnowledgePackSource) -> None:
    record = json.loads(read_engineering_archive_text(source.evidence_archive_path))
    record["fetched_at"] = (utc_now() - timedelta(days=31)).isoformat()
    write_engineering_archive_bytes(source.evidence_archive_path, json.dumps(record).encode())


async def _change_parsed(db, source: EngineeringKnowledgePackSource) -> None:
    write_engineering_archive_bytes(source.parsed_archive_path, b"- Java 25 migration needs no review of removed APIs.")


async def _change_raw(db, source: EngineeringKnowledgePackSource) -> None:
    write_engineering_archive_bytes(source.raw_archive_path, b"replaced")


async def _delete_raw(db, source: EngineeringKnowledgePackSource) -> None:
    engineering_archive_filesystem_path(source.raw_archive_path).unlink()


async def _mark_stale(db, source: EngineeringKnowledgePackSource) -> None:
    source.freshness_status = "stale"


async def _reject_source(db, source: EngineeringKnowledgePackSource) -> None:
    source.source_metadata = {**source.source_metadata, "source_audit": {"status": "rejected"}}


OUTDATED = [_age_record, _change_parsed, _change_raw, _delete_raw, _mark_stale, _reject_source]


async def test_a_blocked_build_is_completed_with_cited_facts_and_submitted_through_the_tools(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    before = await _finalize(context, draft)
    assert before["status"] == "draft"

    await cite_every_item(context, draft)
    submitted = await _finalize(context, draft)

    assert (submitted["status"], submitted["blockers"]) == ("pending_review", []), submitted
    fact = draft["evidence_facts"][0]
    source = await _source(db, draft, fact)
    version = await db.get(EngineeringKnowledgePackVersion, draft["pack_version_id"], populate_existing=True)
    items = (await db.execute(select(EngineeringKnowledgePackItem).where(
        EngineeringKnowledgePackItem.pack_version_id == version.id))).scalars().all()
    for item in items:
        assert item.source_id == source.id
        assert item.item_metadata["evidence_fact_ids"] == [fact["fact_id"]]
        assert item.item_metadata["source_uri"] == source.source_uri
        assert item.item_metadata["evidence"][0]["checksum"] == source.checksum
        assert "generated_by" not in item.item_metadata, "the build did not write this content"
    assert version.published_at is None
    assert {entry["metadata"]["evidence_fact_ids"][0] for entry in version.manifest["items"]} == {fact["fact_id"]}


async def test_the_trust_tier_comes_from_the_archived_source_and_the_named_source_leads(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    first = draft["evidence_facts"][0]
    other = next(fact for fact in draft["evidence_facts"] if fact["source_uri"] != first["source_uri"])

    saved = await execute_tool("pack_draft_add_item", cited_item(
        draft, first["fact_id"], other["fact_id"], source_uri=other["source_uri"], trust_tier="community"), context)

    item = await db.get(EngineeringKnowledgePackItem, saved["item_id"])
    assert item.source_id == (await _source(db, draft, other)).id
    assert item.item_metadata["trust_tier"] == "official"
    assert {entry["source_uri"] for entry in item.item_metadata["evidence"]} == {
        first["source_uri"], other["source_uri"]}


@pytest.mark.parametrize("fact_ids", ["fact", {"fact": 1}, [""], [1], [None], [f"f-{n}" for n in range(21)]])
async def test_malformed_fact_ids_are_refused_before_anything_is_written(db, tmp_path, owner, fact_ids):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    refused = await execute_tool("pack_draft_add_item", cited_item(draft, evidence_fact_ids=fact_ids), context)
    assert refused["reason"] == "evidence_fact_ids_invalid"
    await _assert_items_unchanged(db, draft)


async def test_unknown_and_foreign_facts_are_refused_with_the_same_answer(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    foreign = await _create_java_draft(db, owner_id=await _create_person(db))
    foreign_fact = foreign.manifest["evidence_ledger"][0]["fact_id"]
    known = draft["evidence_facts"][0]["fact_id"]

    answers = [await execute_tool("pack_draft_add_item", cited_item(draft, known, fact_id), context)
               for fact_id in ("invented-fact-1", foreign_fact)]

    assert {answer["reason"] for answer in answers} == {"evidence_fact_unknown"}
    assert answers[0]["error"].replace("invented-fact-1", "X") == answers[1]["error"].replace(foreign_fact, "X")
    await _assert_items_unchanged(db, draft)


async def test_a_fact_of_another_source_does_not_prove_the_named_one(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    refused = await execute_tool("pack_draft_add_item", cited_item(
        draft, draft["evidence_facts"][0]["fact_id"], source_uri="https://openjdk.org/elsewhere"), context)
    assert refused["reason"] == "evidence_source_mismatch"
    await _assert_items_unchanged(db, draft)


@pytest.mark.parametrize("spoil", OUTDATED)
async def test_an_outdated_or_changed_source_proves_nothing(db, tmp_path, owner, spoil):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    fact = draft["evidence_facts"][0]
    await spoil(db, await _source(db, draft, fact))
    await db.commit()
    refused = await execute_tool("pack_draft_add_item", cited_item(draft, fact["fact_id"]), context)
    assert refused["reason"] == "evidence_fact_outdated", refused
    await _assert_items_unchanged(db, draft)


@pytest.mark.parametrize("spoil", OUTDATED)
async def test_evidence_that_aged_after_the_citation_blocks_the_submission(db, tmp_path, owner, spoil):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    await cite_every_item(context, draft)
    await spoil(db, await _source(db, draft, draft["evidence_facts"][0]))
    await db.commit()
    result = await _finalize(context, draft)
    assert result["status"] == "draft"
    assert any("match its current archived sources" in blocker for blocker in result["blockers"]), result


@pytest.mark.parametrize("spoil", OUTDATED)
async def test_a_spoiled_source_nobody_cites_blocks_the_submission_as_well(db, tmp_path, owner, spoil):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    await cite_every_item(context, draft)
    cited = draft["evidence_facts"][0]
    uncited = next(fact for fact in draft["evidence_facts"] if fact["source_uri"] != cited["source_uri"])
    await spoil(db, await _source(db, draft, uncited))
    await db.commit()

    result = await _finalize(context, draft)

    assert result["status"] == "draft"
    named = [blocker for blocker in result["blockers"] if "Every Evidence Ledger fact" in blocker]
    assert len(named) == 1 and uncited["fact_id"] in named[0], result
    assert not any("Cited Evidence Ledger facts" in blocker for blocker in result["blockers"]), result


async def test_a_draft_archived_elsewhere_asks_for_a_new_build_that_can_be_submitted(db, tmp_path, owner, monkeypatch):
    context = workspace_context(db, tmp_path, owner)
    old = await built_draft(context)
    assert old["evidence_status"] == {"state": "current", "unproven_fact_count": 0}
    _archive_in(monkeypatch, tmp_path / "other")

    read = (await execute_tool("engineering_pack_get", {"pack_version_id": old["pack_version_id"]}, context))["pack"]
    refused = await execute_tool(
        "pack_draft_add_item", cited_item(old, old["evidence_facts"][0]["fact_id"]), context)
    assert (await _finalize(context, old))["status"] == "draft"

    assert read["evidence_facts"] == [] and read["evidence_status"]["state"] == "rebuild_required"
    assert read["evidence_status"]["unproven_fact_count"] == len(old["evidence_facts"])
    assert refused["reason"] == "evidence_fact_outdated"
    rebuilt = await built_draft(context)
    assert rebuilt["version"] == old["version"] + 1 and rebuilt["evidence_status"]["state"] == "current"
    await cite_every_item(context, rebuilt)
    assert (await _finalize(context, rebuilt))["status"] == "pending_review"


async def test_an_update_without_facts_drops_the_earlier_citation_and_blocks_the_submission(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    await cite_every_item(context, draft)
    key = draft["items"][0]["item_key"]
    await execute_tool("pack_draft_add_item", cited_item(draft, key=key), context)
    result = await _finalize(context, draft)
    assert result["status"] == "draft"
    assert any("must link to Evidence Ledger facts" in blocker and key in blocker for blocker in result["blockers"])


async def test_written_text_never_replaces_a_source_the_build_archived(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    source = await _source(db, draft, {"source_uri": "https://openjdk.org/projects/jdk/25/"})
    raw = read_engineering_archive_text(source.raw_archive_path)
    refused = await execute_tool("pack_draft_add_item", cited_item(
        draft, key="openjdk-jdk-25", source_uri="https://openjdk.org/project"), context)
    assert refused["reason"] == "source_archived_by_build"
    assert read_engineering_archive_text(source.raw_archive_path) == raw


async def test_text_the_agent_archived_itself_creates_no_citable_fact(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    opened = await execute_tool("pack_draft_create", {"pack_name": "Own", "stack_key": "java"}, context)
    draft = {"pack_version_id": opened["pack_version_id"]}
    uri = "https://openjdk.org/projects/jdk/25/"
    await execute_tool("pack_draft_add_item", cited_item(draft, source_uri=uri), context)
    read = await execute_tool("engineering_pack_get", draft, context)
    assert read["pack"]["evidence_facts"] == []
    fact_id = f"{read['pack']['sources'][0]['source_key']}-fact-1"
    refused = await execute_tool("pack_draft_add_item", cited_item(draft, fact_id), context)
    assert refused["reason"] == "evidence_fact_unknown"


async def test_the_build_review_still_applies_when_an_agent_submits_the_draft(db, tmp_path, owner):
    context = workspace_context(db, tmp_path, owner)
    draft = await built_draft(context)
    await cite_every_item(context, draft)
    version = await db.get(EngineeringKnowledgePackVersion, draft["pack_version_id"])
    version.manifest = {**version.manifest, "coverage_matrix": {"passed": False, "missing_areas": ["security_native"]}}
    await db.commit()
    result = await _finalize(context, draft)
    assert result["status"] == "draft"
    assert any("coverage missing: security_native" in blocker for blocker in result["blockers"]), result


async def test_the_offered_schema_carries_the_limit_the_service_enforces():
    schema = KNOWLEDGE_PACK_DEFINITIONS["pack_draft_add_item"]["function"]["parameters"]
    facts = schema["properties"]["evidence_fact_ids"]
    assert (facts["type"], facts["items"]["type"], facts["maxItems"]) == ("array", "string", MAX_CITED_FACTS)
    assert "evidence_fact_ids" not in schema["required"], "a draft may still be written before its evidence exists"


async def _assert_items_unchanged(db, draft: dict) -> None:
    count = await db.scalar(select(func.count(EngineeringKnowledgePackItem.id)).where(
        EngineeringKnowledgePackItem.pack_version_id == draft["pack_version_id"]))
    assert count == len(draft["items"])
