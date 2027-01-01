"""The check proposal store: conventions from repeated corrections, checks drafted on request."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.metrics import check_proposal_metrics
from app.models import AuditLog, CheckProposal, Project
from app.models.runtime.code_intelligence import CodeRepository
from app.services.check_proposal_store import signature_updated
from app.services.check_proposal_store.rules import approve_refusal, instead_refusal
from app.services.check_proposal_store.settings import settings
from app.services.code_style.brief import agent_brief, reviewer_checklist
from app.services.code_style.resolve import effective, flat
from app.services.code_style.store import levels

RULE = {"rule": {"tool": "ruff", "rule_id": "B006"}, "summary": "a mutable default argument"}
MESSAGE = {"what": "a list as a default argument", "why": "it is shared between calls",
           "instead": "default to None and create the list in the function"}
BASE = "/api/v1/workspaces/{ws}/check-proposals"
EXCERPT = "Keep prices in cents as integers, never floats."


def _signature(workspace_id: str, repeats: int, *, ident: str = "sig_cents", source: str = "review_fixed",
               by: list[str] | None = None) -> dict:
    return {"id": ident, "workspace_id": workspace_id, "check_kind": "review", "kind_hint": "lint_rule",
            "repository": "github:octryx/demo-shop", "file_pattern": "shop/**/*.py",
            "message": "Keep prices in cents as integers, never floats.",
            "occurrences": [{"source": source, "at": f"2026-11-1{index}T10:00:00", "excerpt": EXCERPT,
                             **({"run_id": f"run-{index}", "link": f"/chat?run_id=run-{index}"}
                                if source != "pr_comment" else {}), **({"by": by} if by else {})}
                            for index in range(repeats)]
            + [{"source": "not_a_source", "run_id": "x", "at": "2026-11-19T10:00:00"}]}


async def _repository(db, workspace_id: str, name: str = "octryx/demo-shop") -> CodeRepository:
    record = CodeRepository(project_id=workspace_id, name=name, repo_root="/tmp/demo-shop", provider="github",
                            is_active=True, config_json={})
    db.add(record)
    await db.flush()
    return record


async def _rules(db, workspace_id: str, record: CodeRepository | None) -> str:
    for proposal in (await db.execute(select(CheckProposal).where(CheckProposal.workspace_id == workspace_id))).scalars():
        await db.refresh(proposal)
    project = await db.get(Project, workspace_id)
    return str(flat(effective(await levels(db, project=project, record=record), None)).get("rules") or "")


def test_the_settings_say_where_each_value_comes_from():
    found = settings({"check_proposals": {"threshold": 3, "approver_permission": "nobody"}})
    assert found["threshold"] == {"value": 3, "source": "workspace"}
    assert found["approver_permission"] == {"value": "workspace_owner", "source": "default"}  # invalid: default
    assert settings(None)["threshold"] == {"value": 2, "source": "default"}


def test_who_changed_a_proposal_does_not_approve_it_and_a_check_needs_its_proof():
    proposal = {"state": "proposed", "author": {"kind": "platform"}, "edits": [{"by": "u-1"}],
                "proof": {"state": "proven"}}
    assert approve_refusal(proposal, user_id="u-1", may_approve=True, accept_unproven=False).code == "four_eyes_required"
    assert approve_refusal(proposal, user_id="u-2", may_approve=True, accept_unproven=False) is None
    assert approve_refusal(proposal, user_id="u-2", may_approve=False,
                           accept_unproven=False).code == "approver_permission_missing"
    unproven = {**proposal, "proof": {"state": "running"}}
    assert approve_refusal(unproven, user_id="u-2", may_approve=True, accept_unproven=False).code == "proof_missing"
    assert approve_refusal(unproven, user_id="u-2", may_approve=True, accept_unproven=True) is None
    convention = {**proposal, "proof": {"state": "not_applicable"}}
    assert approve_refusal(convention, user_id="u-2", may_approve=True, accept_unproven=False) is None
    assert instead_refusal({"what": "x", "instead": "  "}).code == "instead_required"


@pytest.mark.asyncio
async def test_a_repeated_correction_becomes_a_convention_that_agents_and_reviewers_get_once_approved(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    check_proposal_metrics.reset()
    workspace_id = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    member = await seed_member(db, workspace_id=workspace_id, role="member")
    record = await _repository(db, workspace_id)
    other = await _repository(db, workspace_id, "octryx/other-shop")

    assert await signature_updated(db, _signature(workspace_id, 1)) is None  # below the threshold of 2
    proposal = await signature_updated(db, _signature(workspace_id, 2))
    again = await signature_updated(db, _signature(workspace_id, 3))
    await db.commit()
    await db.refresh(again)
    assert again.id == proposal.id and again.evidence["repeats"] == 3
    assert again.draft["kind"] == "convention" and again.proof == {"state": "not_applicable"}
    assert again.draft["summary"] == f"In shop/**/*.py: {EXCERPT}"
    assert again.draft["rule"] == {"scope": "repository", "repository": "github:octryx/demo-shop"}
    assert again.evidence["occurrences"][0]["link"].startswith("/chat?run_id=")

    base = BASE.format(ws=workspace_id)

    async def post(path: str, body: dict, who: str):
        return await client.post(f"{base}/{proposal.id}/{path}", json=body, headers=bearer(who))

    assert EXCERPT not in await _rules(db, workspace_id, record)
    assert (await post("approve", {}, member)).json()["detail"]["code"] == "approver_permission_missing"
    early = await post("enabled", {"enabled": False, "reason": "not yet"}, owner)
    assert early.status_code == 409 and early.json()["detail"]["code"] == "not_approved"
    assert (await post("edit", {"draft": {"summary": "  "}}, owner)).status_code == 200
    assert (await post("approve", {}, owner)).json()["detail"]["code"] == "four_eyes_required"
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()
    assert (await post("approve", {}, second)).json()["detail"]["code"] == "draft_incomplete"
    lesson = "In shop/**/*.py: prices are integer cents, never floats."
    assert (await post("edit", {"draft": {"summary": lesson}}, second)).status_code == 200
    third = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()
    approved = await post("approve", {}, third)
    assert approved.json()["state"] == "approved"

    assert lesson in await _rules(db, workspace_id, record)
    assert lesson not in await _rules(db, workspace_id, other)  # a repository's lesson stays in its repository
    project = await db.get(Project, workspace_id)
    style = flat(effective(await levels(db, project=project, record=record), None))
    assert lesson in agent_brief({"general": style}) and lesson in reviewer_checklist({"general": style})

    assert (await post("enabled", {"enabled": False, "reason": "x"}, member)).json()["detail"][
        "code"] == "approver_permission_missing"
    assert (await post("enabled", {"enabled": False, "reason": " "}, owner)).json()["detail"]["code"] == "reason_required"
    off = await post("enabled", {"enabled": False, "reason": "too strict for the migration week"}, owner)
    assert off.json()["enabled"] is False
    assert lesson not in await _rules(db, workspace_id, record)
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "check_proposal.switched"))).scalar_one()
    assert audit.details["reason"] == "too strict for the migration week" and audit.details["enabled"] is False
    assert check_proposal_metrics.PROPOSALS.series  # counted at the event


@pytest.mark.asyncio
async def test_a_workspace_wide_convention_reaches_every_repository(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    other = await _repository(db, workspace_id, "octryx/other-shop")
    proposal = await signature_updated(db, _signature(workspace_id, 2))
    await db.commit()
    base = f"{BASE.format(ws=workspace_id)}/{proposal.id}"
    wrong = await client.post(f"{base}/edit", json={"draft": {"rule": {"scope": "everywhere"}}}, headers=bearer(owner))
    assert wrong.status_code == 422 and wrong.json()["detail"]["code"] == "invalid_scope"
    widened = await client.post(f"{base}/edit", json={"draft": {"rule": {"scope": "workspace"}}}, headers=bearer(owner))
    assert widened.json()["draft"]["lands_in"] == "code_style:workspace"
    assert (await client.post(f"{base}/approve", json={}, headers=bearer(second))).json()["state"] == "approved"
    assert EXCERPT in await _rules(db, workspace_id, other) and EXCERPT in await _rules(db, workspace_id, None)


@pytest.mark.asyncio
async def test_a_check_is_drafted_only_on_request_and_then_needs_four_eyes_and_proof(client, db):
    from app.services.check_proposals import worker
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    member = await seed_member(db, workspace_id=workspace_id, role="member")
    proposal_id = (await signature_updated(db, _signature(workspace_id, 2))).id
    await db.commit()

    async def no_signature(_db, _id):
        raise AssertionError("no model call without a person's request")

    assert await worker.draft_due(db, signature_of=no_signature) == 0
    base = BASE.format(ws=workspace_id)

    async def post(path: str, body: dict, who: str):
        return await client.post(f"{base}/{proposal_id}/{path}", json=body, headers=bearer(who))

    assert (await post("draft-check", {}, member)).json()["detail"]["code"] == "approver_permission_missing"
    requested = await post("draft-check", {}, owner)
    assert requested.json()["draft"]["requested"] is True and requested.json()["proof"] == {"state": "not_run"}
    kept = requested.json()["draft"]["convention"]["draft"]
    assert kept["kind"] == "convention" and kept["summary"] == f"In shop/**/*.py: {EXCERPT}"
    back = await post("back-to-convention", {}, owner)
    assert back.json()["draft"]["summary"] == kept["summary"] and back.json()["proof"] == {"state": "not_applicable"}
    assert (await post("back-to-convention", {}, owner)).json()["detail"]["code"] == "no_convention"

    async def no_run(_db, _id):
        return None

    assert (await post("draft-check", {}, owner)).status_code == 200
    assert await worker.draft_due(db, signature_of=no_run) == 0  # nothing to draft from: the convention comes back
    await db.refresh(await db.get(CheckProposal, proposal_id))
    restored = (await client.get(f"{base}/{proposal_id}", headers=bearer(owner))).json()
    assert restored["draft"]["kind"] == "convention" and "check_problem" in restored["draft"]
    assert (await post("draft-check", {}, owner)).status_code == 200
    assert (await post("draft-check", {}, owner)).json()["detail"]["code"] == "not_a_convention"
    no_instead = await post("edit", {"message": {"what": "x", "why": "y"}}, owner)
    assert no_instead.json()["detail"]["code"] == "instead_required"
    assert (await post("approve", {"accept_unproven": True, "note": "no proof yet, team agreed"}, owner)).json()[
        "detail"]["code"] == "draft_incomplete"
    assert (await post("edit", {"draft": RULE, "message": MESSAGE}, owner)).status_code == 200
    assert (await post("approve", {}, owner)).json()["detail"]["code"] == "four_eyes_required"
    assert (await post("approve", {}, second)).json()["detail"]["code"] == "proof_missing"
    approved = await post("approve", {"accept_unproven": True, "note": "proof follows"}, second)
    assert approved.json()["state"] == "approved" and approved.json()["decision"]["accept_unproven"] is True
    actions = (await db.execute(select(AuditLog.action).where(AuditLog.project_id == workspace_id))).scalars().all()
    assert "check_proposal.check_requested" in actions


@pytest.mark.asyncio
async def test_a_rejection_names_its_reason_and_a_stranger_sees_nothing(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    other_workspace = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    stranger = await seed_member(db, workspace_id=other_workspace, role="owner")
    proposal_id = (await signature_updated(db, _signature(workspace_id, 2))).id
    await db.commit()
    base = BASE.format(ws=workspace_id)
    assert (await client.get(base, headers=bearer(stranger))).status_code in (403, 404)
    listed = (await client.get(base, params={"state": "proposed"}, headers=bearer(owner))).json()
    assert [item["id"] for item in listed["items"]] == [proposal_id] and listed["may_approve"] is True
    assert "occurrences" not in listed["items"][0]["evidence"]
    empty = await client.post(f"{base}/{proposal_id}/reject", json={"reason": " "}, headers=bearer(owner))
    assert empty.json()["detail"]["code"] == "reason_required"
    rejected = await client.post(f"{base}/{proposal_id}/reject", json={"reason": "we allow it in scripts"},
                                 headers=bearer(owner))
    assert rejected.json()["state"] == "rejected" and rejected.json()["decision"]["reason"] == "we allow it in scripts"
    assert (await client.get(f"{base}/settings", headers=bearer(owner))).json()["threshold"]["value"] == 2


@pytest.mark.asyncio
async def test_who_made_the_correction_never_approves_its_convention_alone(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    commenter = await seed_member(db, workspace_id=workspace_id, role="owner")
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    proposal = await signature_updated(db, _signature(workspace_id, 2, source="pr_comment", by=[commenter]))
    await db.commit()
    base = f"{BASE.format(ws=workspace_id)}/{proposal.id}"
    alone = await client.post(f"{base}/approve", json={}, headers=bearer(commenter))
    assert alone.json()["detail"]["code"] == "four_eyes_required"
    no_run = await client.post(f"{base}/draft-check", json={}, headers=bearer(second))
    assert no_run.json()["detail"]["code"] == "no_run_to_draft_from"  # a PR comment has no run's code to draft from
    assert (await client.post(f"{base}/approve", json={}, headers=bearer(second))).json()["state"] == "approved"


@pytest.mark.asyncio
async def test_the_conventions_in_the_team_rules_are_bounded_newest_first(db):
    from datetime import timedelta

    from app.services.check_proposal_store.conventions import KIND
    from app.services.code_style.schema_values import MAX_TEXT
    from app.time_utils import utc_now
    from tests.knowledge_evidence_seed_support import seed_workspace

    workspace_id = await seed_workspace(db)
    record = await _repository(db, workspace_id)
    for index in range(14):
        summary = f"Rule {index:02d}: " + "keep amounts in integer cents " * 9
        db.add(CheckProposal(workspace_id=workspace_id, signature_id=f"sig-{index}", state="approved", evidence={},
                             draft={"kind": KIND, "summary": summary, "lands_in": "code_style:workspace",
                                    "rule": {"scope": "workspace", "repository": "github:octryx/demo-shop"}},
                             message={}, old_instances={}, proof={"state": "not_applicable"}, severity="warning",
                             enabled=True, author={"kind": "platform"}, edits=[],
                             created_at=utc_now() - timedelta(minutes=60 - index)))
    await db.flush()
    project = await db.get(Project, workspace_id)
    workspace_rules = str((await levels(db, project=project, record=record))["workspace"]["rules"])
    assert len(workspace_rules) <= MAX_TEXT + 120 and "Rule 13" in workspace_rules and "Rule 00" not in workspace_rules
    assert "older approved conventions are left out" in workspace_rules
