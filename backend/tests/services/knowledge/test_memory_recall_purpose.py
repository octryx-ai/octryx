"""Recall purpose and expiry: an empty search never becomes a list, listing is asked for by name, and an expired memory
is neither recalled, listed, corrected nor revived by an inference."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.models.project.knowledge_memory import KnowledgeMemoryItem, MemoryAuthorClass
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.memory import control
from app.services.knowledge.memory.capture import MemoryProvenance, remember
from app.services.knowledge.memory.errors import MemoryRefusedError
from app.services.knowledge.memory.recall import RecallPurpose, RecallRequest, parse_recall_request, recall
from app.time_utils import utc_now
from app.tool_definitions.knowledge_memory import get_knowledge_memory_definitions
from app.tools.knowledge_memory.recall import MemoryRecallTool
from app.tools.knowledge_memory.remember import MemoryRememberTool
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace, tool_context

REMEMBER = MemoryRememberTool()
RECALL = MemoryRecallTool()


async def _world(db):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    context = tool_context(user_id=user_id, project_id=workspace_id, project_ids=[workspace_id], db=db)
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace_id)
    return user_id, context, authorized


@pytest.mark.parametrize("params", [{}, {"query": ""}, {"query": "   "}, {"query": "?! a"}, {"purpose": "search"}])
async def test_an_empty_search_returns_nothing_and_says_why(db, params):
    _user_id, context, _authorized = await _world(db)
    await REMEMBER.execute({"text": "Releases are cut on Thursdays."}, context)

    result = await RECALL.execute(params, context)
    assert (result["state"], result["items"], result["item_count"]) == ("no_match", [], 0)
    assert (result["purpose"], result["reason"]) == ("search", "query_required")
    # Naming a class does not turn the empty search into a list either.
    assert (await RECALL.execute({**params, "classes": ["personal"]}, context))["items"] == []


async def test_a_list_is_its_own_purpose_and_a_search_without_match_stays_plain(db):
    _user_id, context, _authorized = await _world(db)
    first = await REMEMBER.execute({"text": "Releases are cut on Thursdays."}, context)
    team = await REMEMBER.execute(
        {"text": "Reviews need two people.", "scope": "workspace", "class": "convention"}, context
    )

    listed = await RECALL.execute({"purpose": "list"}, context)
    assert (listed["state"], listed["purpose"]) == ("ok", "list") and "reason" not in listed
    assert {item["memory_id"] for item in listed["items"]} == {first["memory_id"], team["memory_id"]}
    narrowed = await RECALL.execute({"purpose": "list", "query": "", "classes": ["convention"]}, context)
    assert [item["memory_id"] for item in narrowed["items"]] == [team["memory_id"]]

    missed = await RECALL.execute({"query": "kubernetes"}, context)
    assert missed["state"] == "no_match" and "reason" not in missed


async def test_an_unclear_purpose_is_refused_and_the_service_holds_the_rule_itself(db):
    user_id, context, authorized = await _world(db)
    await REMEMBER.execute({"text": "Releases are cut on Thursdays."}, context)

    for params in ({"purpose": "list", "query": "releases"}, {"purpose": "everything"}, {"purpose": ""}, {"purpose": 1}):
        refused = await RECALL.execute(params, context)
        assert (refused["state"], refused["reason"]) == ("invalid_request", "invalid_request"), params

    assert parse_recall_request("releases", None, None).purpose == RecallPurpose.SEARCH
    bare = RecallRequest(terms=(), classes=(), limit=8)
    assert await recall(db, authorized=authorized, user_id=user_id, request=bare) == []
    schema = get_knowledge_memory_definitions()["memory_recall"]["function"]["parameters"]["properties"]["purpose"]
    assert set(schema["enum"]) == {member.value for member in RecallPurpose} and schema["default"] == "search"


async def test_an_expired_memory_is_out_of_every_reading_and_cannot_be_revived(db):
    user_id, context, authorized = await _world(db)
    recorded = await REMEMBER.execute({"text": "The gateway freeze is active.", "expires_in_days": 3}, context)
    assert recorded["expires_at"]
    row = await db.get(KnowledgeMemoryItem, recorded["memory_id"])
    row.expires_at = utc_now() - timedelta(minutes=1)
    await db.flush()

    assert (await RECALL.execute({"query": "gateway freeze"}, context))["items"] == []
    assert (await RECALL.execute({"purpose": "list"}, context))["items"] == []
    assert await control.list_memory(db, authorized=authorized, user_id=user_id) == []
    [entry] = await control.list_memory(db, authorized=authorized, user_id=user_id, include_history=True)
    assert entry["state"] == "expired"
    for change in (
        control.confirm_memory(db, authorized=authorized, user_id=user_id, memory_id=row.id),
        control.correct_memory(db, authorized=authorized, user_id=user_id, memory_id=row.id, text="It is over."),
    ):
        with pytest.raises(MemoryRefusedError) as refused:
            await change
        assert refused.value.reason == "not_active"

    inferred = await remember(
        db,
        authorized=authorized,
        provenance=MemoryProvenance(user_id=user_id, session_id="later", turn_ref="turn-9"),
        text="The gateway freeze is active.",
        author_class=MemoryAuthorClass.MODEL_INFERRED,
    )
    assert (inferred.outcome, inferred.item.id) == ("withdrawn", row.id)
    # The person may state it again: a new memory, not the old one revived.
    restated = await REMEMBER.execute({"text": "The gateway freeze is active."}, context)
    assert restated["state"] == "recorded" and restated["memory_id"] != row.id


async def test_expired_rows_do_not_hide_active_ones_from_the_list(db, monkeypatch):
    user_id, context, authorized = await _world(db)
    active = await REMEMBER.execute({"text": "Active statement."}, context)
    for number in range(3):
        old = await REMEMBER.execute({"text": f"Old statement {number}.", "expires_in_days": 1}, context)
        (await db.get(KnowledgeMemoryItem, old["memory_id"])).expires_at = utc_now() - timedelta(days=1)
    await db.flush()
    monkeypatch.setattr(control, "MAX_LISTED", 2)

    listed = await control.list_memory(db, authorized=authorized, user_id=user_id)
    assert [entry["id"] for entry in listed] == [active["memory_id"]]


async def test_a_restated_expiry_replaces_the_earlier_one(db):
    _user_id, context, _authorized = await _world(db)
    first = await REMEMBER.execute({"text": "The test tenant is reserved.", "expires_in_days": 2}, context)
    again = await REMEMBER.execute({"text": "The test tenant is reserved.", "expires_in_days": 30}, context)
    assert again["memory_id"] == first["memory_id"] and again["expires_at"] > first["expires_at"]
    [item] = (await RECALL.execute({"query": "tenant"}, context))["items"]
    assert item["expires_at"] == again["expires_at"]
