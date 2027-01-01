"""Answer corrections: private drafts, explicit confirmation, and access checked again on every call."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select

from app.models import Message, MessageFeedback, Session, UserProject
from app.models.project.knowledge_answer_correction import KnowledgeAnswerCorrection
from app.models.project.knowledge_answer_feedback import KnowledgeAnswerFeedback
from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.corrections.contract import answer_digest
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.privacy.personal_records import delete_personal_records
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_outsider, seed_workspace
from tests.policy_engine_support import bearer

pytestmark = pytest.mark.asyncio

QUOTE = "The cache expires after one hour"
CORRECTION = "The cache expires after ten minutes"
SOURCE = f"{CORRECTION}.\n".encode()
GUIDE_URL = "https://docs.example.invalid/guide"


@dataclass
class Scene:
    client: object
    db: object
    workspace_id: str
    user_id: str
    message: Message
    key: str

    @property
    def base(self) -> str:
        return f"/chat/api/sessions/{self.message.session_id}/messages/{self.message.id}/corrections"

    async def get(self, path: str = "", *, user_id: str | None = None, **params):
        return await self.client.get(f"{self.base}{path}", params=params, headers=bearer(user_id or self.user_id))

    async def post(self, path: str, body: dict, *, user_id: str | None = None):
        return await self.client.post(f"{self.base}{path}", json=body, headers=bearer(user_id or self.user_id))

    def draft(self, **changes) -> dict[str, str]:
        return {"quote": QUOTE, "correction": CORRECTION, "evidence_key": self.key,
                "answer_hash": answer_digest(self.message.content), **changes}

    async def rows(self) -> int:
        return await self.db.scalar(select(func.count()).select_from(KnowledgeAnswerCorrection))


async def _source(db, workspace_id: str, author_id: str, *, name: str = "guide", data: bytes = SOURCE,
                  url: str | None = None, **stated) -> str:
    runtime, _, _ = build_runtime()
    authorized = await authorize_workspace(
        db, current_user=await fetch_user(db, author_id), workspace_id=workspace_id, require_author=True)
    ingested = await ingest_text_source(
        db, runtime=runtime, authorized=authorized, source_key=name, display_title=name.title(),
        declared_media_type="text/plain; charset=utf-8", data=data, created_by=author_id, source_url=url,
        **stated)
    await EvidenceProjector(runtime).project_once(db, worker_id="corrections", project_id=workspace_id)
    await db.commit()
    return derive_evidence_key(ingested.revision_id, 1)


async def _message(db, user_id: str, workspace_id: str | None, content: str, *, role: str = "assistant") -> Message:
    session = Session(id=str(uuid.uuid4()), user_id=user_id, project_id=workspace_id, agent_type="chat", metadata_={})
    db.add(session)
    await db.flush()
    message = Message(id=str(uuid.uuid4()), session_id=session.id, role=role, content=content)
    db.add(message)
    await db.commit()
    return message


@pytest_asyncio.fixture
async def scene(client, db) -> Scene:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    key = await _source(db, workspace_id, user_id)
    message = await _message(db, user_id, workspace_id, f"{QUOTE} [{key}].")
    return Scene(client, db, workspace_id, user_id, message, key)


def _code(response) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]["code"]


async def test_a_draft_is_confirmed_explicitly_and_checks_candidates(scene):
    listed = await scene.get()
    assert listed.status_code == 200, listed.text
    assert listed.json() == {"items": [], "answer_hash": answer_digest(scene.message.content),
                             "evidence_keys": [scene.key]}
    assert listed.headers["cache-control"] == "no-store"
    assert CORRECTION in (await scene.get("/evidence", key=scene.key)).json()["text"]

    created = await scene.post("", scene.draft())
    assert created.status_code == 200, created.text
    draft = created.json()
    assert draft == {"id": draft["id"], "state": "draft", **scene.draft()}
    assert (await scene.post("", scene.draft())).json() == draft and await scene.rows() == 1

    assert (await scene.post(f"/{draft['id']}/check", {"answer": QUOTE})).status_code == 404
    assert [item["state"] for item in (await scene.get()).json()["items"]] == ["draft"]

    confirmed = {**draft, "state": "confirmed"}
    for _ in range(2):
        assert (await scene.post(f"/{draft['id']}/confirm", {})).json() == confirmed
    assert (await scene.get()).json()["items"] == [confirmed]
    for candidate, state in ((f"{CORRECTION} [{scene.key}].", "matched"), (f"{QUOTE}.", "contradicted"),
                             ("Nothing about it.", "inconclusive")):
        assert (await scene.post(f"/{draft['id']}/check", {"answer": candidate})).json() == {"state": state}
    for model in (MessageFeedback, KnowledgeAnswerFeedback):
        assert await scene.db.scalar(select(func.count()).select_from(model)) == 0


async def test_a_stale_answer_is_neither_corrected_nor_confirmed(scene):
    old = scene.draft()
    draft = (await scene.post("", old)).json()
    scene.message.content = f"{QUOTE} [{scene.key}]. Edited."
    await scene.db.commit()
    assert _code(await scene.post("", old)) == (409, "answer_changed")
    assert _code(await scene.post(f"/{draft['id']}/confirm", {})) == (409, "answer_changed")
    assert (await scene.get()).json()["items"] == []


@pytest.mark.parametrize(("changes", "status", "code"), [
    ({"quote": "the cache expires after one hour"}, 422, "quote_not_in_answer"),
    ({"correction": f" {QUOTE} "}, 422, "correction_unchanged"),
    ({"correction": "The setting is password=" + "x" * 16}, 422, "secret_detected"),
    ({"correction": "The cache\u202eexpires"}, 422, "invalid_text"),
    ({"evidence_key": f"{'a' * 32}:1"}, 404, "evidence_unavailable"),
    ({"evidence_key": "not a key"}, 404, "evidence_unavailable"),
])
async def test_an_invalid_correction_is_refused_and_stores_nothing(scene, changes, status, code):
    assert _code(await scene.post("", scene.draft(**changes))) == (status, code)
    assert await scene.rows() == 0


@pytest.mark.parametrize("category", ["cause", "value", "validity", "source"])
async def test_a_category_is_stored_and_makes_a_draft_of_its_own(scene, category):
    plain = (await scene.post("", scene.draft())).json()
    assert (await scene.post("", scene.draft(category="other"))).json() == plain
    chosen = await scene.post("", scene.draft(category=category))
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["category"] == category and chosen.json()["id"] != plain["id"]
    assert (await scene.post("", scene.draft(category=category))).json() == chosen.json()
    stored = await scene.db.scalars(select(KnowledgeAnswerCorrection.category))
    assert sorted(stored) == sorted([category, "other"])
    confirmed = (await scene.post(f"/{chosen.json()['id']}/confirm", {})).json()
    assert (confirmed["state"], confirmed["category"]) == ("confirmed", category)


async def test_an_unknown_category_is_refused(scene):
    for category in ("tone", "", None):
        assert (await scene.post("", scene.draft(category=category))).status_code == 422
    assert await scene.rows() == 0


async def test_the_preview_states_only_what_the_source_recorded(scene):
    silent = (await scene.get("/evidence", key=scene.key)).json()
    assert (silent["source_changed_at"], silent["products"], silent["version"]) == (None, [], None)

    dated = await _source(
        scene.db, scene.workspace_id, scene.user_id, name="dated", url=GUIDE_URL,
        source_changed_at=datetime(2026, 3, 4, 12, tzinfo=UTC), products=["alpha", "beta"], version="2.1")
    scene.message.content = f"{QUOTE} [{dated}]."
    await scene.db.commit()
    stated = (await scene.get("/evidence", key=dated)).json()
    assert datetime.fromisoformat(stated["source_changed_at"]) == datetime(2026, 3, 4, 12, tzinfo=UTC)
    assert (stated["products"], stated["version"]) == (["alpha", "beta"], "2.1")


async def test_unknown_fields_are_refused(scene):
    assert (await scene.post("", scene.draft(state="confirmed"))).status_code == 422
    draft = (await scene.post("", scene.draft())).json()
    assert (await scene.post(f"/{draft['id']}/confirm", {"force": True})).status_code == 422
    assert (await scene.post(f"/{draft['id']}/check", {"answer": "x", "quote": "y"})).status_code == 422


async def _all_calls(scene: Scene, correction_id: str, *, user_id: str | None = None) -> list[tuple[int, str]]:
    return [_code(response) for response in (
        await scene.get(user_id=user_id),
        await scene.get("/evidence", user_id=user_id, key=scene.key),
        await scene.post("", scene.draft(), user_id=user_id),
        await scene.post(f"/{correction_id}/confirm", {}, user_id=user_id),
        await scene.post(f"/{correction_id}/check", {"answer": "x"}, user_id=user_id),
    )]


async def test_only_the_chat_owner_reaches_the_answer_and_only_while_a_member(scene):
    draft = (await scene.post("", scene.draft())).json()
    colleague = await seed_member(scene.db, workspace_id=scene.workspace_id, role="admin")
    outsider = await seed_outsider(scene.db)
    await scene.db.commit()
    for other in (colleague, outsider):
        assert set(await _all_calls(scene, draft["id"], user_id=other)) == {(404, "answer_not_found")}
    assert (await scene.client.get(scene.base)).status_code == 401

    await scene.db.execute(delete(UserProject).where(UserProject.user_id == scene.user_id))
    await scene.db.commit()
    assert set(await _all_calls(scene, draft["id"])) == {(404, "answer_not_found")}


async def test_a_draft_stays_private_when_the_chat_changes_hands(scene):
    draft = (await scene.post("", scene.draft())).json()
    colleague = await seed_member(scene.db, workspace_id=scene.workspace_id, role="admin")
    session = await scene.db.get(Session, scene.message.session_id)
    session.user_id = colleague
    await scene.db.commit()
    assert (await scene.get(user_id=colleague)).json()["items"] == []
    for path, body in (("confirm", {}), ("check", {"answer": "x"})):
        refused = await scene.post(f"/{draft['id']}/{path}", body, user_id=colleague)
        assert _code(refused) == (404, "correction_not_found")


async def _nothing_is_served(scene: Scene, correction_id: str) -> None:
    listed = (await scene.get()).json()
    assert (listed["items"], listed["evidence_keys"]) == ([], [])
    refused = await _all_calls_but_the_list(scene, correction_id)
    assert set(refused) == {(404, "evidence_unavailable")}


async def _all_calls_but_the_list(scene: Scene, correction_id: str) -> list[tuple[int, str]]:
    return [_code(response) for response in (
        await scene.get("/evidence", key=scene.key),
        await scene.post("", scene.draft()),
        await scene.post(f"/{correction_id}/confirm", {}),
        await scene.post(f"/{correction_id}/check", {"answer": "x"}),
    )]


@pytest.mark.parametrize("confirmed", [False, True])
async def test_a_revoked_source_hides_the_correction_and_its_preview(scene, confirmed):
    draft = (await scene.post("", scene.draft())).json()
    if confirmed:
        assert (await scene.post(f"/{draft['id']}/confirm", {})).status_code == 200
    scene.db.add(KnowledgeSourceAcl(project_id=scene.workspace_id, source_key="guide", restriction="restricted"))
    await scene.db.commit()
    await _nothing_is_served(scene, draft["id"])


async def test_a_newer_source_revision_ends_the_old_citation(scene):
    draft = (await scene.post("", scene.draft())).json()
    await _source(scene.db, scene.workspace_id, scene.user_id, data=b"The cache expires after a day.\n")
    await _nothing_is_served(scene, draft["id"])


async def test_a_source_is_cited_by_its_link_but_not_by_being_readable(scene):
    linked = await _source(scene.db, scene.workspace_id, scene.user_id, name="linked", url=GUIDE_URL)
    scene.message.content = f"{QUOTE} [Linked]({GUIDE_URL})."
    await scene.db.commit()
    assert (await scene.get()).json()["evidence_keys"] == [linked]
    draft = (await scene.post("", scene.draft(evidence_key=linked))).json()
    await scene.post(f"/{draft['id']}/confirm", {})
    check = f"/{draft['id']}/check"
    assert (await scene.post(check, {"answer": f"{CORRECTION} [Linked]({GUIDE_URL})."})).json() == {"state": "matched"}
    assert (await scene.post(check, {"answer": f"{CORRECTION} [Other]({GUIDE_URL}/other)."})).json() == {
        "state": "inconclusive"
    }
    assert _code(await scene.post("", scene.draft())) == (404, "evidence_unavailable")


async def test_another_workspaces_source_is_unavailable_even_to_its_member(scene):
    other = await seed_workspace(scene.db)
    author = await seed_member(scene.db, workspace_id=other, role="admin")
    scene.db.add(UserProject(user_id=scene.user_id, project_id=other, role="member"))
    foreign = await _source(scene.db, other, author)
    scene.message.content = f"{QUOTE} [{foreign}]."
    await scene.db.commit()
    assert (await scene.get()).json()["evidence_keys"] == []
    assert _code(await scene.get("/evidence", key=foreign)) == (404, "evidence_unavailable")
    assert _code(await scene.post("", scene.draft(evidence_key=foreign))) == (404, "evidence_unavailable")


async def test_only_an_assistant_answer_in_a_workspace_can_be_corrected(scene):
    question = await _message(scene.db, scene.user_id, scene.workspace_id, QUOTE, role="user")
    loose = await _message(scene.db, scene.user_id, None, QUOTE)
    for message, code in ((question, "assistant_answer_required"), (loose, "workspace_required")):
        scene.message = message
        assert _code(await scene.get()) == (409, code)


async def test_a_privacy_deletion_removes_drafts_and_keeps_confirmed_cases(scene):
    confirmed = (await scene.post("", scene.draft())).json()
    await scene.post(f"/{confirmed['id']}/confirm", {})
    await scene.post("", scene.draft(correction="The cache expires after five minutes"))
    assert await scene.rows() == 2
    await delete_personal_records(scene.db, scene.user_id)
    assert (await scene.db.scalars(select(KnowledgeAnswerCorrection.id))).all() == [confirmed["id"]]


async def test_review_requires_current_access_and_explicit_renewal(scene):
    from datetime import timedelta

    from app.time_utils import utc_now

    base = f"/api/v1/workspaces/{scene.workspace_id}/knowledge/verifications"
    headers = bearer(scene.user_id)
    draft = (await scene.post("", scene.draft())).json()
    case = f"{base}/{draft['id']}"
    assert (await scene.client.get(base, headers=headers)).json()["items"] == []
    await scene.post(f"/{draft['id']}/confirm", {})
    member = await seed_member(scene.db, workspace_id=scene.workspace_id, role="member")
    await scene.db.commit()
    assert (await scene.client.get(base, headers=bearer(member))).status_code == 403
    response = await scene.client.get(base, headers=headers)
    assert response.status_code == 200, response.text
    item, = response.json()["items"]
    assert item["reason"] == "current"
    assert "no-store" in response.headers["cache-control"]
    claim = {"action": "claim", "version": item["version"]}
    claimed = await scene.client.post(case + "/review", headers=headers, json=claim)
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["reviewer"]
    assert (await scene.client.post(case + "/review", headers=headers, json=claim)).status_code == 409
    key = await _source(scene.db, scene.workspace_id, scene.user_id, data=b"The current policy lasts ten minutes.")
    changed, = (await scene.client.get(base, headers=headers)).json()["items"]
    assert changed["reason"] == "changed"
    comparison = (await scene.client.get(case + "/evidence", headers=headers)).json()
    assert comparison["previous"] is None
    assert comparison["current"].startswith("The current policy")
    candidate = {"answer": f"{CORRECTION} [{key}]."}
    assert (await scene.client.post(case + "/check", headers=headers, json=candidate)).status_code == 409
    today = utc_now().date()
    renew = {"action": "verify", "version": changed["version"], "valid_until": today.isoformat()}
    assert (await scene.client.post(case + "/review", headers=headers, json=renew)).status_code == 409
    renew["valid_until"] = (today + timedelta(days=1)).isoformat()
    renewed = await scene.client.post(case + "/review", headers=headers, json=renew)
    assert renewed.json()["reason"] == "current", renewed.text
    assert (await scene.client.post(case + "/check", headers=headers, json=candidate)).json() == {"state": "matched"}
    scene.db.add(KnowledgeSourceAcl(project_id=scene.workspace_id, source_key="guide", restriction="restricted"))
    await scene.db.commit()
    assert (await scene.client.get(base, headers=headers)).json()["items"] == []
    assert (await scene.client.get(case + "/evidence", headers=headers)).status_code == 404
    assert (await scene.client.post(case + "/check", headers=headers, json=candidate)).status_code == 404
    assert (await scene.client.post(case + "/review", headers=headers, json=renew)).status_code == 404


async def test_retirement_blocks_both_check_routes(scene):
    base = f"/api/v1/workspaces/{scene.workspace_id}/knowledge/verifications"
    headers = bearer(scene.user_id)
    draft = (await scene.post("", scene.draft())).json()
    await scene.post(f"/{draft['id']}/confirm", {})
    item, = (await scene.client.get(base, headers=headers)).json()["items"]
    path = f"/{draft['id']}"
    retire = {"action": "retire", "version": item["version"]}
    assert (await scene.client.post(base + path + "/review", headers=headers, json=retire)).json()["reason"] == "retired"
    assert (await scene.get()).json()["items"] == []
    assert (await scene.post(path + "/check", {"answer": QUOTE})).status_code == 404
    assert (await scene.client.post(base + path + "/check", headers=headers, json={"answer": QUOTE})).status_code == 409


async def test_anonymization_removes_the_quote_and_draft(scene):
    from datetime import timedelta

    from app.services.privacy.service import apply_retention_policies, upsert_retention_policy
    from app.time_utils import utc_now

    assert (await scene.post("", scene.draft())).status_code == 200
    scene.message.created_at = utc_now() - timedelta(days=60)
    await scene.db.commit()
    await upsert_retention_policy(scene.db, payload={"entity_type": "messages", "action": "anonymize", "ttl_days": 30})
    await apply_retention_policies(scene.db)
    assert await scene.rows() == 0


async def test_confirmed_case_survives_handover_but_expiry_stops_both_checks(scene):
    from app.models import KnowledgeVerification
    from app.time_utils import utc_now

    draft = (await scene.post("", scene.draft())).json()
    await scene.post(f"/{draft['id']}/confirm", {})
    new_owner = await seed_member(scene.db, workspace_id=scene.workspace_id, role="admin")
    session = await scene.db.get(Session, scene.message.session_id)
    session.user_id = new_owner
    scene.db.add(KnowledgeVerification(
        case_id=draft["id"], project_id=scene.workspace_id, verified_key=scene.key,
        valid_until=utc_now().date(), version=str(uuid.uuid4()), retired=False,
    ))
    await scene.db.commit()
    base = f"/api/v1/workspaces/{scene.workspace_id}/knowledge/verifications"
    headers = bearer(new_owner)
    item, = (await scene.client.get(base, headers=headers)).json()["items"]
    assert item["reason"] == "expired"
    path = f"/{draft['id']}/check"
    assert (await scene.client.post(base + path, headers=headers, json={"answer": QUOTE})).status_code == 409
    assert (await scene.post(path, {"answer": QUOTE}, user_id=new_owner)).status_code == 404
    assert (await scene.get(user_id=new_owner)).json()["items"] == []


async def test_verification_evidence_is_workspace_bound(scene):
    draft = (await scene.post("", scene.draft())).json()
    await scene.post(f"/{draft['id']}/confirm", {})
    other = await seed_workspace(scene.db)
    reviewer = await seed_member(scene.db, workspace_id=other, role="admin")
    member = await seed_member(scene.db, workspace_id=scene.workspace_id, role="member")
    await scene.db.commit()

    async def evidence(workspace, case, user):
        path = f"/api/v1/workspaces/{workspace}/knowledge/verifications/{case}/evidence"
        return await scene.client.get(path, headers=bearer(user) if user else {})

    known, missing = draft["id"], str(uuid.uuid4())
    workspace = scene.workspace_id
    assert (await evidence(workspace, known, scene.user_id)).status_code == 200
    assert (await evidence(workspace, missing, scene.user_id)).status_code == 404
    for target, caller in [(workspace, None), (workspace, member), (workspace, reviewer), (other, reviewer)]:
        denied = await evidence(target, known, caller)
        unknown = await evidence(target, missing, caller)
        assert denied.status_code == unknown.status_code in (401, 403, 404)
        actual, expected = denied.json(), unknown.json()
        for body in (actual, expected):
            body.pop("request_id", None)
        assert actual == expected
