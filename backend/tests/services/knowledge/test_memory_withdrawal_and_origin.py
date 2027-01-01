"""Withdrawal and origin: what a person forgot or corrected is not captured again from the same source or by an agent,
and one source read twice is one statement."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.models import Message, Session, WorkItem, WorkItemHandoff
from app.models.project.knowledge_memory import KnowledgeMemoryItem, MemoryAuthorClass
from app.services.agent_board.handoff_memory import capture_handoff_memory
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.memory.auto_capture import capture_turn_memories
from app.services.knowledge.memory.capture import MemoryProvenance, remember
from app.services.knowledge.memory.control import correct_memory, forget_memory
from app.services.knowledge.memory.settings import set_automatic_capture
from app.time_utils import utc_now
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace

RULE = "Never touch the auth schema"


class _Handoffs:
    def __init__(self, db, workspace_id: str, user_id: str, item: WorkItem) -> None:
        self.db, self.workspace_id, self.user_id, self.item, self.version = db, workspace_id, user_id, item, 0

    async def capture(self, rule: str, *, author: str = "agent", later: bool = False):
        self.version += 1
        created = utc_now() + (timedelta(minutes=1) if later else timedelta())
        handoff = WorkItemHandoff(
            id=str(uuid.uuid4()), project_id=self.workspace_id, work_item_id=self.item.id, version=self.version,
            author_kind=author, author_user_id=self.user_id, created_at=created, sections={"rules": rule},
        )
        self.db.add(handoff)
        await self.db.flush()
        return handoff, await capture_handoff_memory(self.db, handoff)


async def _world(db):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace_id)
    item = WorkItem(id=str(uuid.uuid4()), project_id=workspace_id, source_type="jira", source_key="BRD-1",
                    title="Login")
    db.add(item)
    await db.flush()
    return user_id, authorized, _Handoffs(db, workspace_id, user_id, item)


async def _active(db, workspace_id: str) -> list[KnowledgeMemoryItem]:
    rows = await db.execute(
        select(KnowledgeMemoryItem).where(
            KnowledgeMemoryItem.project_id == workspace_id, KnowledgeMemoryItem.state.in_(("observed", "confirmed"))
        )
    )
    return list(rows.scalars())


async def test_a_forgotten_handoff_lesson_stays_out_until_a_person_states_it_again(db):
    user_id, authorized, handoffs = await _world(db)
    handoff, outcome = await handoffs.capture(RULE)
    assert outcome == ["recorded"]
    [memory] = await _active(db, authorized.project_id)
    await forget_memory(db, authorized=authorized, user_id=user_id, memory_id=memory.id)

    assert await capture_handoff_memory(db, handoff) == ["withdrawn"]
    # An agent carrying the wording into its next handoff does not bring it back either.
    assert (await handoffs.capture(RULE, later=True))[1] == ["withdrawn"]
    assert await _active(db, authorized.project_id) == []

    assert (await handoffs.capture("Ship behind a flag", later=True))[1] == ["recorded"], "another lesson is new"
    assert (await handoffs.capture(RULE, author="human", later=True))[1] == ["recorded"]


async def test_a_corrected_lesson_is_not_replaced_by_its_old_wording(db):
    user_id, authorized, handoffs = await _world(db)
    for author in ("agent", "human"):
        rule = f"{RULE} ({author})"
        handoff, outcome = await handoffs.capture(rule, author=author, later=author == "human")
        assert outcome == ["recorded"]
        wrong = next(row for row in await _active(db, authorized.project_id) if row.session_id == handoff.id)
        handoff.created_at = utc_now() - timedelta(minutes=1)
        await db.flush()
        corrected = await correct_memory(
            db, authorized=authorized, user_id=user_id, memory_id=wrong.id, text=f"Ask before a change ({author})"
        )
        assert await capture_handoff_memory(db, handoff) == ["withdrawn"]
        active = {row.id for row in await _active(db, authorized.project_id)}
        assert corrected.id in active and wrong.id not in active

    inferred = await remember(
        db, authorized=authorized, provenance=MemoryProvenance(user_id=user_id, session_id="s", turn_ref="t"),
        text=f"BRD-1 rules: {RULE} (agent)", scope="workspace", item_class="convention",
        author_class=MemoryAuthorClass.MODEL_INFERRED,
    )
    assert inferred.outcome == "withdrawn"


async def test_agents_may_return_to_an_earlier_lesson_they_replaced_themselves(db):
    _user_id, authorized, handoffs = await _world(db)
    for rule in ("First rule", "Second rule", "First rule"):
        assert (await handoffs.capture(rule))[1] == ["recorded"]
    assert [row.text for row in await _active(db, authorized.project_id)] == ["BRD-1 rules: First rule"]


async def test_the_same_source_read_twice_confirms_nothing(db):
    user_id, authorized, handoffs = await _world(db)
    handoff, _ = await handoffs.capture(RULE, author="human")
    assert await capture_handoff_memory(db, handoff) == ["already_known"]
    [lesson] = await _active(db, authorized.project_id)
    assert (lesson.author_class, lesson.state) == ("human_stated", "observed")

    async def state_it(turn_ref: str, author_class=MemoryAuthorClass.HUMAN_STATED):
        return await remember(
            db, authorized=authorized, text="I review in the morning.", author_class=author_class,
            provenance=MemoryProvenance(user_id=user_id, session_id="chat-1", turn_ref=turn_ref),
        )

    assert (await state_it("turn-1")).outcome == "recorded"
    assert (await state_it("turn-1")).outcome == "already_known"
    inferred = await state_it("turn-2", MemoryAuthorClass.MODEL_INFERRED)
    assert (inferred.outcome, inferred.item.state) == ("already_known", "observed")
    stated = await state_it("turn-3")
    assert (stated.outcome, stated.item.state) == ("confirmed", "confirmed")


async def test_a_turn_whose_memory_was_forgotten_is_not_captured_again(db):
    user_id, authorized, _handoffs = await _world(db)
    await set_automatic_capture(db, authorized.project_id, enabled=True)
    session = Session(user_id=user_id, project_id=authorized.project_id, agent_type="diagnosis")
    db.add(session)
    await db.flush()
    db.add(Message(session_id=session.id, role="user", content="I always prefer answers in short bullet lists."))
    await db.flush()
    calls: list[str] = []

    class Model:
        async def json(self, *, system: str, user: str) -> dict:
            calls.append(user)
            return {"memories": [{"class": "personal", "text": "Prefers short bullet lists.",
                                  "user_quote": "I always prefer answers in short bullet lists"}]}

    async def factory(_db, *, project_id: str):
        return Model()

    assert (await capture_turn_memories(db, session_id=session.id, model_factory=factory)).recorded == 1
    [memory] = await _active(db, authorized.project_id)
    await forget_memory(db, authorized=authorized, user_id=user_id, memory_id=memory.id)

    again = await capture_turn_memories(db, session_id=session.id, model_factory=factory)
    assert (again.reason, again.recorded, len(calls)) == ("withdrawn", 0, 1)
    assert await _active(db, authorized.project_id) == []
