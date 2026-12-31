"""Knowledge signals: reviewers only, readable sources only, and a version that moves only with the evidence."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import pytest_asyncio

from app.models import KnowledgeVerification, Message, Session
from app.models.project.knowledge_answer_correction import KnowledgeAnswerCorrection
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.attention import knowledge_signals as module
from app.services.attention.knowledge_signals import knowledge_signals
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.corrections.contract import answer_digest
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.memory import verification
from app.services.knowledge.memory.control import forget_memory
from app.services.knowledge.memory.feedback_capture import record_answer_feedback
from app.services.knowledge.memory.feedback_contract import parse_answer_feedback
from app.services.knowledge.projection.projector import EvidenceProjector
from app.time_utils import utc_now
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_outsider, seed_workspace

pytestmark = pytest.mark.asyncio

QUOTE = "The cache expires after one hour"
CONTRADICTORY = b"We decided to use the queue, valid from 2026-05-10, valid through 2026-05-01."
ENDED = b"We decided to use the queue, valid from 2026-01-01, valid through 2026-02-01."


@dataclass
class Scene:
    db: object
    workspace_id: str
    user_id: str

    async def signals(self, user_id: str | None = None, workspace_id: str | None = None) -> list[dict]:
        user = await fetch_user(self.db, user_id or self.user_id)
        return await knowledge_signals(self.db, user, workspace_id or self.workspace_id)

    async def auth(self):
        return await authorize_workspace(
            self.db, current_user=await fetch_user(self.db, self.user_id), workspace_id=self.workspace_id)

    async def source(self, data: bytes, name: str = "guide") -> str:
        runtime, _, _ = build_runtime()
        ingested = await ingest_text_source(
            self.db, runtime=runtime, authorized=await self.auth(), source_key=name, display_title=name.title(),
            declared_media_type="text/plain; charset=utf-8", data=data, created_by=self.user_id)
        projector = EvidenceProjector(runtime)
        # Superseding a revision can enqueue maintenance before the next publication.
        for _ in range(10):
            outcome = await projector.project_once(self.db, worker_id="signals", project_id=self.workspace_id)
            if outcome and outcome.revision_id == ingested.revision_id and outcome.applied:
                break
        else:
            pytest.fail("The requested revision was not projected")
        await self.db.commit()
        return derive_evidence_key(ingested.revision_id, 1)

    async def answer(self) -> tuple[Session, Message]:
        session = Session(id=str(uuid.uuid4()), user_id=self.user_id, project_id=self.workspace_id,
                          agent_type="chat", metadata_={})
        self.db.add(session)
        await self.db.flush()
        message = Message(id=str(uuid.uuid4()), session_id=session.id, role="assistant", content=f"{QUOTE}.")
        self.db.add(message)
        await self.db.commit()
        return session, message

    async def case(self, key: str, correction: str = "Ten minutes", state: str = "confirmed") -> str:
        _, message = await self.answer()
        row = KnowledgeAnswerCorrection(
            project_id=self.workspace_id, message_id=message.id, user_id=self.user_id, quote=QUOTE,
            correction=correction, evidence_key=key, answer_hash=answer_digest(message.content),
            fingerprint=uuid.uuid4().hex, state=state)
        self.db.add(row)
        await self.db.commit()
        return row.id

    async def restrict(self, name: str = "guide") -> None:
        self.db.add(KnowledgeSourceAcl(project_id=self.workspace_id, source_key=name, restriction="restricted"))
        await self.db.commit()


@pytest_asyncio.fixture
async def scene(db) -> Scene:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    await db.commit()
    return Scene(db, workspace_id, user_id)


def _params(signal: dict) -> dict[str, str]:
    parts = urlsplit(signal["href"])
    assert parts.path == "/chat"
    return {name: values[0] for name, values in parse_qs(parts.query).items()}


async def test_a_new_revision_signals_changed_evidence_and_a_claim_keeps_its_version(scene):
    old = await scene.source(b"Entries live ten minutes.")
    case_id = await scene.case(old)
    assert await scene.signals() == []

    new = await scene.source(b"Entries live one day.")
    signal, = await scene.signals()
    assert set(signal) == {"kind", "subject", "reason", "evidence", "href", "version"}
    assert (signal["kind"], signal["subject"]) == ("evidence_changed", "Reviewed statement: Guide")
    assert signal["evidence"] == [old, new]
    assert _params(signal) == {"area": "knowledge", "tab": "knowledgeMemory", "workspace_id": scene.workspace_id}
    assert QUOTE not in repr(signal) and "one day" not in repr(signal)

    auth = await scene.auth()
    case = await verification.get_case(scene.db, auth, case_id)
    await verification.review(scene.db, auth, case, action="claim", valid_until=None, version=case.version)
    await scene.db.commit()
    assert await scene.signals() == [signal]

    newer = await scene.source(b"Entries live two days.")
    changed, = await scene.signals()
    assert changed["evidence"] == [old, newer] and changed["version"] != signal["version"]


async def test_an_ended_verification_expires_and_a_retired_one_is_silent(scene):
    key = await scene.source(b"Entries live ten minutes.")
    today = utc_now().date()
    review = KnowledgeVerification(
        case_id=await scene.case(key), project_id=scene.workspace_id, verified_key=key,
        valid_until=today + timedelta(days=1), version=str(uuid.uuid4()), retired=False)
    scene.db.add(review)
    await scene.db.commit()
    assert await scene.signals() == []

    review.valid_until = today
    review.version = str(uuid.uuid4())
    await scene.db.commit()
    signal, = await scene.signals()
    assert (signal["kind"], signal["evidence"]) == ("evidence_expired", [key])
    assert today.isoformat() in signal["reason"]

    review.retired = True
    review.version = str(uuid.uuid4())
    await scene.db.commit()
    assert await scene.signals() == []


async def test_only_different_confirmed_corrections_conflict(scene):
    first = await scene.source(b"Entries live ten minutes.")
    second = await scene.source(b"Entries live five minutes.", name="manual")
    await scene.case(first, "Ten minutes")
    await scene.case(second, "ten  MINUTES")
    await scene.case(second, "Five minutes", state="draft")
    assert await scene.signals() == []

    await scene.case(second, "Five minutes")
    signal, = await scene.signals()
    assert signal["kind"] == "decision_conflict"
    assert set(signal["evidence"]) == {first, second}
    assert await scene.signals() == [signal]

    # Without the second source, its corrections are unreadable and nothing conflicts.
    await scene.restrict("manual")
    assert await scene.signals() == []


@pytest.mark.parametrize(("data", "kind"), [(CONTRADICTORY, "decision_conflict"), (ENDED, "evidence_expired")])
async def test_documented_decisions_are_assessed_by_their_stated_dates(scene, data, kind):
    key = await scene.source(data)
    signal, = await scene.signals()
    assert (signal["kind"], signal["evidence"]) == (kind, [key])
    assert signal["subject"] == "Documented decision: Guide"
    params = _params(signal)
    assert params["tab"] == "knowledgeSources" and params["document"]
    assert "queue" not in repr(signal)
    assert await scene.signals() == [signal]
    await scene.restrict()
    assert await scene.signals() == []


async def test_a_disliked_source_or_completeness_is_a_gap_until_it_is_forgotten(scene):
    user = await fetch_user(scene.db, scene.user_id)

    async def rate(**aspects):
        session, message = await scene.answer()
        outcome = await record_answer_feedback(
            scene.db, user=user, session=session, message=message,
            feedback=parse_answer_feedback(rating="bad", disliked="Private wording.", aspects=aspects))
        await scene.db.commit()
        return outcome

    await rate(sources="liked", speed="disliked")
    assert await scene.signals() == []
    outcome = await rate(sources="disliked", completeness="disliked")
    signal, = await scene.signals()
    assert (signal["kind"], signal["evidence"]) == ("knowledge_gap", [outcome.feedback.id])
    assert signal["subject"] == "Answer feedback: sources and completeness"
    assert "Private wording" not in repr(signal)

    await forget_memory(scene.db, authorized=await scene.auth(), user_id=scene.user_id, memory_id=outcome.item.id)
    await scene.db.commit()
    assert await scene.signals() == []


async def test_only_a_reviewer_of_this_workspace_gets_signals(scene):
    await scene.source(CONTRADICTORY)
    member = await seed_member(scene.db, workspace_id=scene.workspace_id, role="member")
    owner = await seed_member(scene.db, workspace_id=scene.workspace_id, role="owner")
    outsider = await seed_outsider(scene.db)
    other = await seed_workspace(scene.db)
    await scene.db.commit()
    assert len(await scene.signals()) == len(await scene.signals(owner)) == 1
    assert await scene.signals(member) == await scene.signals(outsider) == []
    for workspace_id in (other, str(uuid.uuid4()), "not a workspace"):
        assert await scene.signals(workspace_id=workspace_id) == []


async def test_one_kind_is_capped_and_does_not_hide_another(scene, monkeypatch):
    monkeypatch.setattr(module, "MAX_PER_KIND", 2)
    await scene.source(ENDED, name="manual")
    old = await scene.source(b"Entries live ten minutes.")
    for _ in range(3):
        await scene.case(old)
    await scene.source(b"Entries live one day.")
    assert [signal["kind"] for signal in await scene.signals()] == [
        "evidence_changed", "evidence_changed", "evidence_expired"]
