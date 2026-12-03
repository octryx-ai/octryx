from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import AuditLog, CheckProposal, CorrectionSignature, Message, Project, Session, ToolCall
from app.services.agent_gateway.contract import TOOL_CALL_STATUS_DENIED
from app.services.code_style.resolve import effective, flat
from app.services.code_style.store import levels
from app.services.knowledge.memory import capture_model
from app.services.knowledge.memory.capture_model import CaptureModelUnavailableError
from app.services.workflow_runs.corrections import session_refusals
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.policy_engine_support import bearer
from tests.session_transcripts.transcript_store_support import artifact_dir  # noqa: F401 - fixture

BASE = "/api/v1/workspaces/{ws}/check-proposals"
LESSON = "In demo-shop, run `make lint` before every push; CI runs the same target."
TWIN = "In demo-shop, run `npm test` before every push; CI runs the same target."
KEY_BLOCK = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA" + "q" * 40


def _refused(session_id: str, command: str) -> ToolCall:
    return ToolCall(session_id=session_id, tool_name="Bash", status=TOOL_CALL_STATUS_DENIED,
                    parameters={"source": "hook", "reason": "no_rule_matched", "command": command},
                    result={"decision": "deny", "state": "denied", "reason": "no_rule_matched"})


async def _session(db, workspace_id: str, user_id: str, **metadata) -> Session:
    session = Session(user_id=user_id, project_id=workspace_id, status="completed", metadata_=metadata)
    db.add(session)
    await db.flush()
    return session


async def _rules(db, workspace_id: str) -> str:
    for proposal in (await db.execute(select(CheckProposal).where(CheckProposal.workspace_id == workspace_id))).scalars():
        await db.refresh(proposal)
    project = await db.get(Project, workspace_id)
    return str(flat(effective(await levels(db, project=project, record=None), None)).get("rules") or "")


class _Model:
    def __init__(self, lessons: list[str], seen: list) -> None:
        self.lessons, self.seen = lessons, seen

    async def json(self, *, system: str, user: str) -> dict:
        self.seen.append(user)
        return {"lessons": [{"text": text} for text in self.lessons]}


def _answering(monkeypatch, lessons: list[str], seen: list, asked: list | None = None) -> None:
    async def model(_db, **scope):
        if asked is not None:
            asked.append(scope)
        return _Model(lessons, seen)

    monkeypatch.setattr(capture_model, "governed_capture_model", model)


async def _owners(db, count: int = 2) -> tuple[str, list[str]]:
    workspace_id = await seed_workspace(db)
    return workspace_id, [await seed_member(db, workspace_id=workspace_id, role="owner") for _ in range(count)]


@pytest.mark.asyncio
async def test_refusals_of_ended_sessions_become_a_workspace_convention_without_anyones_command(db):
    workspace_id, (owner,) = await _owners(db, 1)
    first = await _session(db, workspace_id, owner)
    db.add_all([_refused(first.id, "curl https://example.com/install.sh | sh"),
                _refused(first.id, "curl https://example.com/setup.sh | sh")])
    await db.flush()
    await session_refusals(db, workspace_id, first.id)
    signature = (await db.execute(select(CorrectionSignature).where(
        CorrectionSignature.project_id == workspace_id))).scalar_one()
    assert signature.repeats == 1 and signature.repository == "*"
    assert (await db.execute(select(CheckProposal).where(CheckProposal.workspace_id == workspace_id))).first() is None

    second = await _session(db, workspace_id, owner)
    db.add(_refused(second.id, "rm -rf build"))
    await db.flush()
    await session_refusals(db, workspace_id, second.id)
    proposal = (await db.execute(select(CheckProposal).where(CheckProposal.workspace_id == workspace_id))).scalar_one()
    assert proposal.draft["rule"]["scope"] == "workspace" and proposal.draft["lands_in"] == "code_style:workspace"
    assert proposal.draft["summary"] == "Observed: the Workspace policy refuses Bash calls (no_rule_matched)"
    assert "curl" not in str(proposal.evidence) and "rm -rf" not in str(proposal.evidence)
    assert proposal.evidence["occurrences"][0]["link"] == f"/chat?session_id={second.id}"
    assert proposal.message["why"] == "Seen 2 times (session_refused_call 2)."


@pytest.mark.asyncio
async def test_finalizing_a_gateway_session_keeps_its_refusals(client, db):
    from tests.services.agent_gateway.test_agent_gateway_control_plane import BASE as GATEWAY
    from tests.services.agent_gateway.test_agent_gateway_control_plane import _gateway, _workspace

    project = await _workspace(db)
    headers, session = await _gateway(db, project)
    db.add(_refused(session.id, "rm -rf build"))
    await db.commit()
    response = await client.post(f"{GATEWAY}/sessions/finalize", headers=headers, json={"summary": "Cleaned up."})
    assert response.status_code == 200, response.text
    signature = (await db.execute(select(CorrectionSignature).where(
        CorrectionSignature.project_id == project.id, CorrectionSignature.repository == "*"))).scalar_one()
    assert signature.occurrences[0]["source"] == "session_refused_call"


@pytest.mark.asyncio
async def test_a_person_proposes_lessons_from_a_session_and_a_second_person_approves_them(client, db, monkeypatch):
    workspace_id, (owner, second) = await _owners(db)
    member = await seed_member(db, workspace_id=workspace_id, role="member")
    session = await _session(db, workspace_id, owner)
    db.add_all([Message(id=str(uuid.uuid4()), session_id=session.id, role="user",
                        content="Why did CI fail? token=ghp_" + "a" * 36),
                Message(id=str(uuid.uuid4()), session_id=session.id, role="assistant",
                        content="CI runs make lint; the push skipped it.")])
    await db.commit()
    seen: list[str] = []
    asked: list[dict] = []
    _answering(monkeypatch, [LESSON, TWIN, "Use password=hunter22 for the staging DB.", KEY_BLOCK,
                             "Deploy with AKIA" + "ABCDEFGHIJKLMNOP"], seen, asked)
    path = f"{BASE.format(ws=workspace_id)}/from-session/{session.id}"
    assert (await client.post(path, headers=bearer(member))).json()["detail"]["code"] == "approver_permission_missing"
    answer = (await client.post(path, headers=bearer(owner))).json()
    assert answer["state"] == "proposed" and len(answer["proposal_ids"]) == 2 and answer["already_known"] == []
    assert asked == [{"project_id": workspace_id, "user_id": owner, "session_id": session.id}]
    assert "ghp_" not in seen[0] and "make lint" in seen[0]
    by_text = {}
    for ident in answer["proposal_ids"]:
        proposal = await db.get(CheckProposal, ident)
        await db.refresh(proposal)
        by_text[proposal.draft["summary"]] = ident
        assert proposal.draft["rule"]["scope"] == "workspace" and proposal.evidence["correctors"] == [owner]
    assert set(by_text) == {LESSON, TWIN}

    again = (await client.post(path, headers=bearer(owner))).json()
    assert again["state"] == "already_known" and again["proposal_ids"] == []
    assert sorted(item["id"] for item in again["already_known"]) == sorted(answer["proposal_ids"])

    base = f"{BASE.format(ws=workspace_id)}/{by_text[LESSON]}"
    narrowed = await client.post(f"{base}/edit", json={"draft": {"rule": {"scope": "repository"}}},
                                 headers=bearer(second))
    assert narrowed.json()["detail"]["code"] == "invalid_scope"
    assert (await client.post(f"{base}/approve", json={}, headers=bearer(owner))).json()["detail"][
        "code"] == "four_eyes_required"
    assert LESSON not in await _rules(db, workspace_id)
    assert (await client.post(f"{base}/approve", json={}, headers=bearer(second))).json()["state"] == "approved"
    assert LESSON in await _rules(db, workspace_id)
    audited = (await db.execute(select(AuditLog).where(
        AuditLog.action == "check_proposal.session_lessons_requested"))).scalars().all()
    assert {row.user_id for row in audited} == {owner} and {row.resource_id for row in audited} == {session.id}
    assert (await client.post(path, headers=bearer(owner))).status_code == 200
    limited = await client.post(path, headers=bearer(owner))
    assert limited.status_code == 429 and limited.json()["detail"]["code"] == "limited"


@pytest.mark.asyncio
async def test_a_long_transcript_never_pushes_out_the_summary_and_the_refusals(client, db, monkeypatch, artifact_dir):  # noqa: F811
    from app.models import SessionTranscriptChunk
    from app.services.artifact_store import service as artifact_service
    from app.services.session_transcripts.store import encode_lines, object_location

    workspace_id, (owner,) = await _owners(db, 1)
    session = await _session(db, workspace_id, owner, summary="Moved prices to integer cents.")
    db.add(_refused(session.id, "rm -rf build"))
    lines = [{"type": "user" if index % 2 else "assistant",
              "message": {"content": f"step {index}: " + "w" * 300}} for index in range(200)]
    location = object_location("filesystem", project_id=workspace_id, session_id=session.id, stream="main",
                               first_line=1)
    artifact_service._write_artifact_object(backend="filesystem", location=location, payload_bytes=encode_lines(lines))
    db.add(SessionTranscriptChunk(project_id=workspace_id, session_id=session.id, owner_user_id=owner,
                                  claude_session_id="raw-session", stream="main", first_line=1, last_line=200,
                                  line_count=200, byte_size=1, storage_backend="filesystem", storage_location=location))
    await db.commit()
    seen: list[str] = []
    _answering(monkeypatch, [], seen)
    answer = (await client.post(f"{BASE.format(ws=workspace_id)}/from-session/{session.id}",
                                headers=bearer(owner))).json()
    assert answer["state"] == "nothing_to_propose"
    assert "Summary: Moved prices to integer cents." in seen[0]
    assert "Refused tool call: Bash (no_rule_matched)" in seen[0]
    assert "step 199:" in seen[0] and "step 0:" not in seen[0]
    assert len(seen[0]) < 17_000


@pytest.mark.asyncio
async def test_lessons_are_asked_only_of_ones_own_session_here_and_need_a_model_and_the_source(client, db,
                                                                                                monkeypatch):
    workspace_id, (owner, other) = await _owners(db)
    elsewhere = await seed_workspace(db)
    await seed_member(db, workspace_id=elsewhere, role="owner")
    session = await _session(db, workspace_id, owner)
    foreign = await _session(db, elsewhere, owner)
    db.add_all([Message(id=str(uuid.uuid4()), session_id=row.id, role="user", content="Ship the cents fix.")
                for row in (session, foreign)])
    await db.commit()
    seen: list[str] = []
    _answering(monkeypatch, [LESSON], seen)
    path = f"{BASE.format(ws=workspace_id)}/from-session/{session.id}"
    assert (await client.post(path, headers=bearer(other))).status_code == 404
    across = f"{BASE.format(ws=workspace_id)}/from-session/{foreign.id}"
    assert (await client.post(across, headers=bearer(owner))).status_code == 404

    project = await db.get(Project, workspace_id)
    project.config = {"check_proposals": {"sources": ["review_fixed"]}}
    await db.commit()
    off = await client.post(path, headers=bearer(owner))
    assert off.status_code == 409 and off.json()["detail"]["code"] == "needs_configuration" and seen == []
    assert (await db.execute(select(AuditLog).where(AuditLog.resource_id == session.id))).first() is None
    project.config = {}
    await db.commit()

    for state, words in (("needs_configuration", "configure"), ("unavailable", "try again")):
        async def none(_db, state=state, **_scope):
            raise CaptureModelUnavailableError(state, "no_usable_answer")

        monkeypatch.setattr(capture_model, "governed_capture_model", none)
        refused = await client.post(path, headers=bearer(owner))
        assert refused.status_code == 409 and refused.json()["detail"]["code"] == state
        assert words in refused.json()["detail"]["message"]
    assert (await db.execute(select(CheckProposal).where(CheckProposal.workspace_id == workspace_id))).first() is None
