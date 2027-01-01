"""Feedback an agent submits is a report: unconfirmed, outside every count of people's ratings, and never in the place of
a person's own rating or of a withdrawn one."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from sqlalchemy import func, select

from app.models import Message, MessageFeedback, Session
from app.models.project.knowledge_answer_feedback import KnowledgeAnswerFeedback
from app.models.project.knowledge_memory import KnowledgeMemoryItem
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.memory.answer_feedback import submit_session_message_feedback
from app.services.knowledge.memory.control import forget_memory
from app.services.knowledge.memory.feedback_query import list_feedback, parse_feedback_filter, summarize_feedback
from app.services.mcp_extra_knowledge import mcp_knowledge_feedback
from app.services.session.feedback import load_feedback_target
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace


async def _world(db):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    user = await fetch_user(db, user_id)
    session = Session(id=str(uuid.uuid4()), user_id=user_id, project_id=workspace_id, agent_type="chat", metadata_={})
    message = Message(id=str(uuid.uuid4()), session_id=session.id, role="assistant", content="An answer.", model="m")
    db.add_all([session, message])
    await db.commit()
    authorized = await authorize_workspace(db, current_user=user, workspace_id=workspace_id)
    return SimpleNamespace(db=db, user=user, user_id=user_id, message=message, authorized=authorized)


async def _by_agent(world, rating: str, **fields) -> dict:
    return await mcp_knowledge_feedback(
        world.db, caller=None, user=world.user, workspace_id=world.authorized.project_id,
        arguments={"session_id": world.message.session_id, "message_id": world.message.id, "rating": rating, **fields},
    )


async def _by_person(world, rating: str, **fields):
    return await submit_session_message_feedback(
        world.db, load_target=load_feedback_target, session_id=world.message.session_id, message_id=world.message.id,
        rating=rating, user_id=world.user_id, **fields,
    )


async def _summary(world) -> dict:
    return await summarize_feedback(world.db, authorized=world.authorized, where=parse_feedback_filter())


async def _item(world) -> KnowledgeMemoryItem:
    row = (await world.db.execute(select(KnowledgeAnswerFeedback))).scalars().one()
    return await world.db.get(KnowledgeMemoryItem, row.memory_item_id)


async def _transport_ratings(world) -> list[int]:
    return list((await world.db.execute(select(MessageFeedback.rating))).scalars())


async def test_agent_feedback_is_an_unconfirmed_report_outside_the_counts(db):
    world = await _world(db)
    result = await _by_agent(world, "good", liked="Clear steps.", aspects={"clarity": "liked"})
    assert (result["state"], result["counted_as_person_rating"]) == ("recorded", False)
    item = await _item(world)
    assert (item.author_class, item.state) == ("model_inferred", "observed")
    # Repeating it adds no weight.
    assert (await _by_agent(world, "good", aspects={"clarity": "liked"}))["state"] == "recorded"
    assert (await _item(world)).state == "observed"

    summary = await _summary(world)
    assert (summary["total"], summary["good"], summary["bad"], summary["agent_reported"]) == (0, 0, 0, 1)
    assert summary["by_workflow"] == [] and all(entry["liked"] == 0 for entry in summary["by_aspect"])
    [listed] = await list_feedback(db, authorized=world.authorized, where=parse_feedback_filter())
    assert (listed["author_class"], listed["memory_state"]) == ("model_inferred", "observed")
    # Analytics reads the transport rows, so an agent's report leaves none.
    assert await _transport_ratings(world) == []


async def test_a_persons_rating_replaces_the_report_and_is_never_replaced_by_one(db):
    world = await _world(db)
    await _by_agent(world, "good")
    await _by_person(world, "bad", disliked="A step was missing.")
    item = await _item(world)
    assert (item.author_class, item.state) == ("human_stated", "confirmed")
    summary = await _summary(world)
    assert (summary["total"], summary["bad"], summary["agent_reported"]) == (1, 1, 0)

    refused = await _by_agent(world, "good")
    assert (refused["state"], refused["reason"]) == ("denied", "person_rating_exists")
    row = (await db.execute(select(KnowledgeAnswerFeedback))).scalars().one()
    assert (row.rating, row.disliked) == ("bad", "A step was missing.")
    assert await _transport_ratings(world) == [-1]


async def test_withdrawn_feedback_leaves_the_counts_and_no_agent_brings_it_back(db):
    world = await _world(db)
    await _by_agent(world, "bad", disliked="Too long.")
    await forget_memory(
        db, authorized=world.authorized, user_id=world.user_id, memory_id=(await _item(world)).id
    )
    refused = await _by_agent(world, "bad", disliked="Too long.")
    assert refused["reason"] == "not_active"
    assert (await db.execute(select(func.count()).select_from(KnowledgeMemoryItem))).scalar_one() == 1
    assert (await _summary(world))["agent_reported"] == 0

    await _by_person(world, "good")
    assert (await _summary(world))["total"] == 1
    await forget_memory(
        db, authorized=world.authorized, user_id=world.user_id, memory_id=(await _item(world)).id
    )
    assert (await _summary(world))["total"] == 0
