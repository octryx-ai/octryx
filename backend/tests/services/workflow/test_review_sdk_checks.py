"""Checks the host passes to a review run on the real change and decide with the reviewer; nothing unproven passes."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from octryx_review.engine import CheckResult, Issue, added_lines

from app.models import WorkflowRun
from app.services.workflow_runs import safe_git
from app.services.workflow_runs.review.checks import ReviewChecks
from app.services.workflow_runs.review.runner import review_one, run_due_reviews
from tests.pr_review_bot_flow_support import _git, _no_background, _origin, _payload, _tools, _workspace  # noqa: F401
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_pause import _turn
from tests.workflow_run_review_support import PASS, ScriptedReviewer, _started

pytestmark = pytest.mark.usefixtures("scripted_pool")
MESSAGE, FIX = "Built-in round() rounds half to even.", "Use Decimal.quantize with ROUND_HALF_UP"


@dataclass
class RoundCheck:
    key: str = "no-round"
    severity: str = "critical"
    complete: bool = True
    requests: list = field(default_factory=list)

    def check(self, request):
        self.requests.append(request)
        return CheckResult(tuple(
            Issue("PY-ROUND", self.severity, file, line, MESSAGE, FIX)
            for file, lines in added_lines(request.diff).items() for line, text in lines.items() if "round(" in text
        ), self.complete, "" if self.complete else "one file was not read")


def _host(*checks, **configured):
    async def factory(db, run):
        return ReviewChecks(checks, **configured)
    return factory


async def _due(db, tmp_path):
    run, session = await _started(db, tmp_path)
    await _turn(db, session.id, ["knowledge_search"])
    return run, session, tmp_path / "w"


async def _reviewed(db, run, checks, *answers):
    reviewer = ScriptedReviewer(*(answers or (PASS,)))
    assert await review_one(db, run.id, model_factory=reviewer.factory, review_checks=checks) is True
    await db.refresh(run)
    return reviewer


async def test_a_check_finding_turns_the_reviewers_pass_into_changes_with_its_evidence(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    (root / "package-lock.json").write_text('{"lockfileVersion": 3}\n')
    check = RoundCheck()
    await _reviewed(db, run, _host(check, required=("no-round",)))
    review = run.context["review"]
    (finding,) = review["findings"]
    assert (review["verdict"], finding["severity"], finding["file"], finding["line"]) == (
        "changes", "high", "totals.py", 2)
    assert finding["fix"] == f"[PY-ROUND] {MESSAGE} Fix: {FIX}"
    assert review["review_checks"] == {
        "status": "changes", "reasons": [], "checked": ["no-round"], "target_revision": review["tree"],
        "base_revision": _git(root, "rev-parse", "HEAD"), "freshness_verified": False,
        "issues": [{"rule_id": "PY-ROUND", "severity": "critical", "file": "totals.py", "line": 2,
                    "message": MESSAGE, "fix": FIX, "check_id": finding["id"], "equal": 1}]}
    assert (run.status, run.current_node_id) == ("running", "work")  # the author gets it like any finding
    (request,) = check.requests
    assert request.target_revision == review["tree"] == await safe_git.tree_of(root, request.target_revision)
    assert request.base_revision == _git(root, "rev-parse", "HEAD") and not request.truncated
    assert '+{"lockfileVersion": 3}' in request.diff  # the real patch, not the reviewer's one-line summary


async def test_without_checks_the_review_and_its_record_stay_as_they_were(db, tmp_path):
    run, _session, _root = await _due(db, tmp_path)

    async def none_for_this_run(db, run):
        return None

    await _reviewed(db, run, none_for_this_run)
    assert (run.status, run.context["review"]["verdict"]) == ("completed", "pass")
    assert "review_checks" not in run.context["review"]


@pytest.mark.parametrize(("checks", "configured", "reason"), [
    ((), {"required": ("no-round",)}, "required check is missing"),
    ((RoundCheck(severity="medium", complete=False),), {"required": ("no-round",)}, "one file was not read"),
    ((RoundCheck(severity="low"),), {"required": ("no-round",), "expected_revision": "0" * 40}, "revision is stale"),
])
async def test_a_missing_incomplete_or_stale_check_never_passes(db, tmp_path, checks, configured, reason):
    run, _session, _root = await _due(db, tmp_path)
    await _reviewed(db, run, _host(*checks, **configured))
    pause = run.node_state["pause"]
    assert (run.status, run.pause_reason) == ("paused", "review_no_decision") and "review" not in run.context
    assert "review_checks_incomplete" in pause["message"] and reason in pause["message"]
    assert pause["review_checks"]["status"] == "incomplete"
    found = [issue["message"] for issue in pause["review_checks"]["issues"]]
    assert found == ([MESSAGE] if reason == "one file was not read" else [])  # what was found is not lost


async def test_a_failing_host_configuration_does_not_pass(db, tmp_path):
    run, _session, _root = await _due(db, tmp_path)

    async def broken(db, run):
        raise RuntimeError("no configuration")

    await _reviewed(db, run, broken)
    assert "could not be loaded" in run.node_state["pause"]["message"]


async def test_a_change_that_only_deletes_is_checked_too(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "totals")
    base = _git(root, "rev-parse", "HEAD")
    (root / "totals.py").unlink()
    run.context = {**dict(run.context or {}), "base_sha": base}
    await db.commit()
    await _reviewed(db, run, _host(RoundCheck(), required=("no-round",)))
    checks = run.context["review"]["review_checks"]
    assert (run.status, checks["status"], checks["checked"]) == ("completed", "pass", ["no-round"])


async def test_the_expected_commit_is_compared_by_its_tree(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    base = _git(root, "rev-parse", "HEAD")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "totals")
    run.context = {**dict(run.context or {}), "base_sha": base}
    await db.commit()
    await _reviewed(db, run, _host(RoundCheck(severity="low"), required=("no-round",),
                                   expected_revision=_git(root, "rev-parse", "HEAD")))
    review = run.context["review"]
    assert (run.status, review["verdict"]) == ("completed", "pass")  # low is a note on the workflow's scale
    assert [item["severity"] for item in review["findings"]] == ["low"]
    assert review["review_checks"]["freshness_verified"] is True


async def test_the_reviewer_naming_the_same_problem_gives_one_finding(db, tmp_path):
    run, _session, _root = await _due(db, tmp_path)
    said = {"severity": "medium", "file": "totals.py", "line": 2, "fix": f"{FIX}."}
    other = {**said, "fix": "Name the unit of the total."}
    await _reviewed(db, run, _host(RoundCheck()), {"verdict": "changes", "summary": "Two.", "findings": [said, other]})
    findings = run.context["review"]["findings"]
    ident = run.context["review"]["review_checks"]["issues"][0]["check_id"]  # the check owns it from the first round
    assert sorted((item["id"], item["severity"]) for item in findings) == [(ident, "high"), ("F2", "medium")]
    assert sum("ROUND_HALF_UP" in item["fix"] for item in findings) == 1


async def test_only_the_check_closes_its_finding_in_a_follow_up(db, tmp_path):
    run, session, root = await _due(db, tmp_path)
    run.loop_counters = {**run.loop_counters, "5": {**run.loop_counters["5"], "limit": 5}}
    await db.commit()
    host = _host(RoundCheck(), required=("no-round",))
    await _reviewed(db, run, host)
    ident = run.context["review"]["findings"][0]["id"]

    def says(status):
        return {"summary": "", "previous": [{"id": ident, "status": status}], "findings": []}

    (root / "totals.py").write_text("# totals\n\ndef total(x):\n    return round(x)\n")
    await _turn(db, session.id, ["knowledge_search"])
    await _reviewed(db, run, host, says("fixed"))
    review = run.context["review"]
    assert [(item["id"], item["line"]) for item in review["findings"]] == [(ident, 4)]  # moved, still the same one
    assert review["follow_up"][0]["status"] == "not_fixed" and not review.get("dropped")

    (root / "totals.py").write_text("def total(x):\n    return x\n")
    run.status, run.current_node_id = "running", "work"
    await db.commit()
    await _turn(db, session.id, ["knowledge_search"])
    await _reviewed(db, run, host, says("not_fixed"))
    review = run.context["review"]
    assert (review["verdict"], review["findings"]) == ("pass", [])
    assert [(item["id"], item["dropped"]) for item in review["dropped"]] == [(ident, "fixed")]


async def test_the_pull_request_bot_posts_the_check_finding_on_its_line(db, monkeypatch, tmp_path):
    from app.services.pr_review_bot.starter import TRIGGER_WEBHOOK, start_review
    from app.services.pull_request_events import pull_request_event
    from tests.pr_review_bot_flow_support import HEADERS

    clone, head = _origin(tmp_path)
    tools = _tools(monkeypatch, clone)
    project_id, _record, _hook = await _workspace(db)
    event = pull_request_event(_payload(head), HEADERS)
    started = await start_review(db, project_id, event, trigger=TRIGGER_WEBHOOK)

    async def host(db, run):
        facts = run.context["pr_review"]
        return ReviewChecks((RoundCheck(),), ("no-round",), expected_revision=facts["reviewed_sha"])

    assert await run_due_reviews(db, model_factory=ScriptedReviewer(PASS).factory, review_checks=host) == 1
    run = await db.get(WorkflowRun, started.run_id)
    await db.refresh(run)
    assert run.context["review"]["review_checks"]["reasons"] == []
    posted = [call[1] for call in tools.calls if call[0] == "post_github_pull_request_review"][-1]
    assert posted["commit_status"]["state"] == "failure"
    (comment,) = posted["comments"]
    assert (comment["path"], comment["line"]) == ("totals.py", 3) and MESSAGE in comment["body"]
