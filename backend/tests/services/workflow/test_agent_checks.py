from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.models import AuditLog, Team, TeamMember, TeamProject, WorkflowRun
from app.models.runtime import AgentCheck
from app.services.check_proposals.agent_checks import run as check_run
from app.services.check_proposals.agent_checks.store import active
from app.services.observability import check_proposal_metrics
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

BASE = "/api/v1/workspaces/{ws}/agent-checks"
RULE = "Money amounts are integer cents; a float price or a round() on money fails."
DIFF = (
    "diff --git a/shop/prices.py b/shop/prices.py\n--- a/shop/prices.py\n+++ b/shop/prices.py\n@@ -1 +1 @@\n"
    "-PRICE = 1999\n+PRICE = 19.99\n"
    "diff --git a/docs/readme.md b/docs/readme.md\n--- a/docs/readme.md\n+++ b/docs/readme.md\n@@ -1 +1 @@\n"
    "-Prices\n+Prices in cents\n"
)


class _Provider:
    # Only the provider's network edge is a stand-in: the review model parses its text as it does a real model's.
    def __init__(self, verdicts: dict[str, str], place: str) -> None:
        self.verdicts, self.calls, self.place = verdicts, [], place

    async def chat(self, *, messages: list[dict], model: str, temperature: float, max_tokens: int) -> dict:
        user = messages[-1]["content"]
        self.calls.append(user)
        keys = [json.loads(line)["key"] for line in user.split("The checks:\n", 1)[1].split("\n\n", 1)[0].splitlines()]
        results = [{"key": key, "verdict": self.verdicts[key], "evidence": [self.place] if self.verdicts[
            key] == "fail" else [], "why": "a float price"} for key in keys if key in self.verdicts]
        return {"content": f"Here is the result.\n{json.dumps({'results': results})}",
                "usage": {"prompt_tokens": 40, "completion_tokens": 12}}


def _model(monkeypatch, verdicts: dict[str, str], place: str = "shop/prices.py:1"):
    from app.services.content_security.model_call_scope import session_call
    from app.services.workflow_runs.review.model import ReviewModel

    provider = _Provider(verdicts, place)
    monkeypatch.setattr("app.agent.providers.get_provider", lambda **_runtime: provider)
    model = ReviewModel([{"model": "stub-model", "provider_name": "stub", "driver": "openai"}],
                        scope=session_call(None))
    model.calls = provider.calls
    return model


def _check(key: str, *, severity: str = "warning", scope: dict | None = None) -> AgentCheck:
    return AgentCheck(workspace_id="ws", key=key, version=1, name=key, rule=RULE, scope=scope or {},
                      severity=severity, state="approved", enabled=True)


@pytest.mark.asyncio
async def test_a_check_is_versioned_and_each_version_needs_a_second_person(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    other_workspace = await seed_workspace(db)
    author = await seed_member(db, workspace_id=workspace_id, role="owner")
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    member = await seed_member(db, workspace_id=workspace_id, role="member")
    stranger = await seed_member(db, workspace_id=other_workspace, role="owner")
    await db.commit()
    base = BASE.format(ws=workspace_id)

    async def post(path: str, body: dict, who: str):
        return await client.post(f"{base}{path}", json=body, headers=bearer(who))

    body = {"name": "Prices in cents", "rule": RULE, "scope": {"paths": ["shop/*.py"]}, "severity": "blocking"}
    assert (await post("", body, member)).json()["detail"]["code"] == "approver_permission_missing"
    assert (await post("", {**body, "scope": {"paths": "shop"}}, author)).json()["detail"]["code"] == "invalid_scope"
    first = (await post("", body, author)).json()
    assert (first["key"], first["version"], first["state"]) == ("prices-in-cents", 1, "proposed")
    assert (await post("", body, second)).json()["detail"]["code"] == "key_taken"
    assert (await post(f"/{first['id']}/approve", {}, author)).json()["detail"]["code"] == "four_eyes_required"
    assert (await post(f"/{first['id']}/approve", {}, second)).json()["state"] == "approved"

    newer = (await post(f"/{first['id']}/change", {"severity": "warning"}, second)).json()
    assert (newer["version"], newer["state"]) == (2, "proposed")
    assert [row.version for row in await active(db, workspace_id)] == [1]  # the approved version stays in force
    again = await post(f"/{first['id']}/change", {"rule": RULE + " Also in tests."}, author)
    assert again.json()["detail"]["code"] == "not_current"
    edited = (await post(f"/{newer['id']}/change", {"rule": RULE + " Also in tests."}, author)).json()
    assert [edit["fields"] for edit in edited["edits"]] == [["rule"]]
    for who in (second, author):  # both wrote this version: neither approves it
        assert (await post(f"/{newer['id']}/approve", {}, who)).json()["detail"]["code"] == "four_eyes_required"
    third = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()
    assert (await post(f"/{newer['id']}/approve", {"note": "fine"}, third)).json()["state"] == "approved"
    history = (await client.get(f"{base}/{newer['id']}/versions", headers=bearer(member))).json()["items"]
    assert [(item["version"], item["state"]) for item in history] == [(1, "superseded"), (2, "approved")]

    assert (await post(f"/{newer['id']}/enabled", {"enabled": False, "reason": " "}, third)).json()["detail"][
        "code"] == "reason_required"
    assert (await post(f"/{newer['id']}/enabled", {"enabled": False, "reason": "noisy in the migration week"},
                       third)).json()["enabled"] is False
    assert await active(db, workspace_id) == []
    assert (await client.get(base, headers=bearer(stranger))).status_code in (403, 404)
    actions = (await db.execute(select(AuditLog.action).where(AuditLog.project_id == workspace_id))).scalars().all()
    assert {"agent_check.created", "agent_check.changed", "agent_check.approved", "agent_check.switched"} <= set(actions)


@pytest.mark.asyncio
async def test_each_check_gets_a_verdict_in_bounded_calls_and_nothing_is_dropped(monkeypatch):
    monkeypatch.setattr(check_run, "CHECKS_PER_CALL", 2)
    monkeypatch.setattr(check_run, "DIFF_PART_CHARS", 120)
    checks = [_check("cents", severity="blocking", scope={"paths": ["shop/*.py"]}), _check("docs-words"),
              _check("elsewhere", scope={"repositories": ["github:acme/other"]}), _check("unanswered")]
    model = _model(monkeypatch, {"cents": "fail", "docs-words": "pass"})
    results = {item["check"].key: item for item in await check_run.run_checks(
        checks, repository="github:acme/pay", diff=DIFF, model=model)}
    assert set(results) == {"cents", "docs-words", "elsewhere", "unanswered"}
    assert len(model.calls) > 2 and all(len(call) < 2_000 for call in model.calls)  # split by checks and diff parts
    assert results["cents"]["verdict"] == "fail" and results["cents"]["evidence"] == ["shop/prices.py:1"]
    assert results["elsewhere"]["verdict"] == "not_applicable"  # another repository: never asked
    assert results["unanswered"]["verdict"] == "error"  # no answer is never a pass
    statuses = {key: check_run.status(item["check"], item) for key, item in results.items()}
    assert statuses["cents"]["state"] == "failure" and statuses["cents"]["context"] == "octryx/check/cents"
    assert statuses["docs-words"]["state"] == "success"
    assert statuses["unanswered"]["state"] == "error"
    warned = check_run.status(_check("soft"), {"verdict": "fail", "evidence": [], "why": "a float price"})
    assert (warned["state"], warned["description"]) == ("success", "Warning: a float price")
    failing = await check_run.run_checks([_check("cents")], repository="acme/pay", diff=DIFF, model="no model")
    assert failing[0]["verdict"] == "error" and failing[0]["why"] == "no model"


@pytest.mark.asyncio
@pytest.mark.usefixtures("scripted_pool")
async def test_the_review_bot_posts_one_status_per_check(db, monkeypatch, tmp_path):
    from app.services.pr_review_bot.events import pull_request_event
    from app.services.pr_review_bot.starter import TRIGGER_WEBHOOK, start_review
    from app.services.workflow_runs.review.runner import run_due_reviews
    from tests.pr_review_bot_flow_support import HEADERS, _origin, _payload, _tools, _workspace
    from tests.workflow_run_review_support import ScriptedReviewer

    check_proposal_metrics.reset()
    clone, head = _origin(tmp_path)
    tools = _tools(monkeypatch, clone)
    project_id, _record, _hook = await _workspace(db, trigger="both")
    db.add(AgentCheck(workspace_id=project_id, key="no-round-on-money", version=1, name="No round on money",
                      rule=RULE, scope={"paths": ["*.py"]}, severity="blocking", state="approved", enabled=True,
                      author={"kind": "person"}, edits=[]))
    await db.flush()
    model = _model(monkeypatch, {"no-round-on-money": "fail"}, place="totals.py:3")

    async def review_model(_db, _run, _factory):
        return model

    monkeypatch.setattr("app.services.check_proposals.worker.model_for_run", review_model)
    started = await start_review(db, project_id, pull_request_event(_payload(head), HEADERS), trigger=TRIGGER_WEBHOOK)
    review = {"verdict": "changes", "summary": "Rounds wrongly.", "findings": [
        {"severity": "high", "file": "totals.py", "line": 3, "fix": "Use half-away-from-zero rounding."}]}
    assert await run_due_reviews(db, model_factory=ScriptedReviewer(review).factory) == 1
    statuses = [arguments["commit_status"] for tool, arguments, _kind in tools.calls
                if tool == "post_github_pull_request_review" and "commit_status" in arguments]
    check = next(item for item in statuses if item["context"] == "octryx/check/no-round-on-money")
    assert check["state"] == "failure" and check["description"].startswith("Fails:")
    assert any(item["context"] == "octryx/review" for item in statuses)
    run = await db.get(WorkflowRun, started.run_id)
    await db.refresh(run)
    kept = run.context["pr_review"]["agent_checks"]
    assert [(item["key"], item["verdict"], item["posted"]) for item in kept] == [("no-round-on-money", "fail", True)]
    assert "totals.py" in model.calls[0]
    assert check_proposal_metrics.AGENT_CHECKS.series


@pytest.mark.asyncio
async def test_a_team_check_is_decided_by_the_team_and_each_workspace_may_switch_it_off(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    other_workspace = await seed_workspace(db)
    unlinked = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    admin = await seed_member(db, workspace_id=workspace_id, role="member")
    member = await seed_member(db, workspace_id=workspace_id, role="member")
    outsider = await seed_member(db, workspace_id=workspace_id, role="owner")
    team = Team(name="Payments platform", created_by=owner)
    db.add(team)
    await db.flush()
    db.add_all([TeamMember(team_id=team.id, user_id=owner, role="owner"),
                TeamMember(team_id=team.id, user_id=admin, role="admin"),
                TeamMember(team_id=team.id, user_id=member, role="member"),
                TeamProject(team_id=team.id, project_id=other_workspace, role="member")])
    await db.commit()

    link = {"project_id": workspace_id, "role": "member"}
    refused = await client.post(f"/api/v1/teams/{team.id}/projects", json=link, headers=bearer(admin))
    assert refused.status_code == 403  # a team admin who is only a member of the Workspace
    assert (await client.post(f"/api/v1/teams/{team.id}/projects", json=link, headers=bearer(owner))).status_code == 200
    linked = (await db.execute(select(AuditLog).where(AuditLog.action == "team.workspace_linked"))).scalar_one()
    assert linked.project_id == workspace_id and linked.user_id == owner

    base = f"/api/v1/teams/{team.id}/agent-checks"

    async def post(path: str, body: dict, who: str):
        return await client.post(f"{base}{path}", json=body, headers=bearer(who))

    body = {"name": "Prices in cents", "rule": RULE, "severity": "blocking"}
    assert (await client.get(base, headers=bearer(outsider))).status_code == 404
    assert (await post("", body, member)).json()["detail"]["code"] == "approver_permission_missing"
    made = (await post("", body, owner)).json()
    assert made["team_id"] == team.id and made["state"] == "proposed"
    assert (await post(f"/{made['id']}/approve", {}, owner)).json()["detail"]["code"] == "four_eyes_required"
    assert (await post(f"/{made['id']}/approve", {}, admin)).json()["state"] == "approved"

    listed = (await client.get(BASE.format(ws=workspace_id), headers=bearer(member))).json()
    assert listed["teams"] == [{"id": team.id, "name": "Payments platform"}] and listed["team_off"] == []
    running = await active(db, workspace_id)
    assert [check_run.ref(check) for check in running] == [f"team/{team.id[:8]}/prices-in-cents"]
    assert await active(db, unlinked) == []
    result = {"verdict": "fail", "evidence": [], "why": "a float price"}
    assert check_run.status(running[0], result)["context"] == f"octryx/check/team/{team.id[:8]}/prices-in-cents"

    here = f"{BASE.format(ws=workspace_id)}/team/{made['id']}/here"
    assert (await client.post(here, json={"enabled": False, "reason": "x"}, headers=bearer(member))).json()[
        "detail"]["code"] == "approver_permission_missing"
    assert (await client.post(here, json={"enabled": False, "reason": " "}, headers=bearer(owner))).json()[
        "detail"]["code"] == "reason_required"
    off = await client.post(here, json={"enabled": False, "reason": "our PRs use decimals"}, headers=bearer(owner))
    assert off.json()["off_here"] is True
    assert await active(db, workspace_id) == []
    assert [check_run.ref(check) for check in await active(db, other_workspace)] == [
        f"team/{team.id[:8]}/prices-in-cents"]
    listed = (await client.get(BASE.format(ws=workspace_id), headers=bearer(member))).json()
    assert listed["team_off"] == [f"{team.id}/prices-in-cents"]
    audited = (await db.execute(select(AuditLog).where(AuditLog.resource_type == "team_agent_check"))).scalars().all()
    assert {row.action for row in audited} == {"agent_check.created", "agent_check.approved",
                                               "agent_check.switched_here"}


@pytest.mark.asyncio
async def test_two_teams_checks_of_the_same_name_keep_their_own_verdicts(monkeypatch):
    from app.models.runtime import TeamAgentCheck

    first = TeamAgentCheck(team_id="0f3a9c21-team-a", key="no-secrets", version=1, name="No secrets", rule=RULE,
                           scope={}, severity="blocking", state="approved", enabled=True)
    second = TeamAgentCheck(team_id="7b11e0d4-team-b", key="no-secrets", version=1, name="No secrets", rule=RULE,
                            scope={}, severity="warning", state="approved", enabled=True)
    model = _model(monkeypatch, {"team/0f3a9c21/no-secrets": "fail", "team/7b11e0d4/no-secrets": "pass"})
    results = await check_run.run_checks([first, second], repository="acme/pay", diff=DIFF, model=model)
    contexts = {check_run.status(item["check"], item)["context"]: item["verdict"] for item in results}
    assert contexts == {"octryx/check/team/0f3a9c21/no-secrets": "fail", "octryx/check/team/7b11e0d4/no-secrets": "pass"}


@pytest.mark.asyncio
async def test_an_unreadable_diff_is_never_a_pass_and_answers_are_read_strictly(monkeypatch):
    checks = [_check("cents", severity="blocking"), _check("docs")]
    unread = await check_run.run_checks(checks, repository="acme/pay", diff=None, model=_model(monkeypatch, {}))
    assert {item["verdict"] for item in unread} == {"error"}
    assert check_run.status(checks[0], unread[0]) == {"state": "error", "context": "octryx/check/cents",
                                                     "description": f"Not checked: {check_run.UNREADABLE}"}
    answer = {"results": [{"key": "cents", "verdict": "fail", "evidence": "shop/prices.py:1", "why": "x"},
                          {"key": "cents", "verdict": "pass", "evidence": [], "why": "y"}]}
    said = check_run.answers(answer, ["cents"])["cents"]
    assert said["verdict"] == "fail" and said["evidence"] == []  # the worst of a repeated key; a string is no list
    outside = {"verdict": "fail", "evidence": ["docs/readme.md:1"], "why": "x"}
    assert check_run.scoped(outside, ["shop/prices.py"])["verdict"] == "not_applicable"
    inside = {"verdict": "fail", "evidence": ["docs/readme.md:1", "shop/prices.py:1"], "why": "x"}
    assert check_run.scoped(inside, ["shop/prices.py"])["evidence"] == ["shop/prices.py:1"]


def test_files_are_named_by_their_new_path_also_with_spaces_and_quotes():
    diff = ('diff --git a/docs/a b/c.md b/docs/a b/c.md\n--- a/docs/a b/c.md\n+++ b/docs/a b/c.md\n@@ -1 +1 @@\n-x\n+y\n'
            'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n--- "a/caf\\303\\251.py"\n'
            '+++ "b/caf\\303\\251.py"\n@@ -1 +1 @@\n-x\n+y\n'
            'diff --git a/gone.py b/gone.py\n--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n')
    assert sorted(check_run.file_diffs(diff)) == ["café.py", "docs/a b/c.md", "gone.py"]


@pytest.mark.asyncio
async def test_approving_a_waiting_version_keeps_the_checks_switch_and_an_empty_change_is_refused(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    author = await seed_member(db, workspace_id=workspace_id, role="owner")
    second = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()
    base = BASE.format(ws=workspace_id)

    async def post(path: str, body: dict, who: str):
        return (await client.post(f"{base}{path}", json=body, headers=bearer(who))).json()

    first = await post("", {"name": "Prices in cents", "rule": RULE}, author)
    await post(f"/{first['id']}/approve", {}, second)
    assert (await post(f"/{first['id']}/change", {"rule": RULE}, author))["detail"]["code"] == "no_change"
    newer = await post(f"/{first['id']}/change", {"severity": "blocking"}, author)
    assert (await post(f"/{first['id']}/enabled", {"enabled": False, "reason": "noisy this week"}, second))[
        "enabled"] is False
    assert (await post(f"/{newer['id']}/approve", {}, second))["enabled"] is False
    assert await active(db, workspace_id) == []
