"""Check findings over several rounds: only a complete check of the whole change closes one, in runs and pull requests."""

from __future__ import annotations

import pytest

from app.models import WorkflowRun, WorkflowRunEvent
from app.services.pr_review_bot.starter import TRIGGER_WEBHOOK, start_review
from app.services.pull_request_events import pull_request_event
from app.services.workflow_runs.review.checks import ReviewChecks
from app.services.workflow_runs.review.runner import run_due_reviews
from tests.pr_review_bot_flow_support import (  # noqa: F401
    HEADERS,
    _git,
    _no_background,
    _origin,
    _payload,
    _tools,
    _workspace,
)
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_review_sdk_checks import FIX, RoundCheck, _due, _host, _reviewed
from tests.test_pr_review_bot_incremental import _push
from tests.test_workflow_run_pause import _turn
from tests.workflow_run_review_support import PASS, ScriptedReviewer

pytestmark = pytest.mark.usefixtures("scripted_pool")
CHECKED = _host(RoundCheck(), required=("no-round",))
UNPROVEN = _host(required=("no-round",))  # the required check is missing: nothing is reported, nothing is proven
OTHER = {"severity": "high", "file": "totals.py", "line": 1, "fix": "Name the currency."}


def _says(**statuses):
    return {"summary": "", "findings": [], "previous": [
        {"id": ident, "status": status} for ident, status in statuses.items()]}


async def _looping(db, tmp_path):
    run, session, root = await _due(db, tmp_path)
    run.loop_counters = {**run.loop_counters, "5": {**run.loop_counters["5"], "limit": 9}}
    run.context = {**dict(run.context or {}), "base_sha": _git(root, "rev-parse", "HEAD")}
    await db.commit()
    return run, session, root


def _narrow(root):
    # A complete check, but only of what came after the first round.
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "totals")
    (root / "totals.py").write_text("def total(x):\n    return round(x)\n# end\n")
    return _host(RoundCheck(), required=("no-round",), base_revision=_git(root, "rev-parse", "HEAD"))


async def _next_round(db, run, session, checks, answer):
    await _turn(db, session.id, ["knowledge_search"])
    await _reviewed(db, run, checks, answer)
    return dict(run.context["review"])


def _lines(review):
    return {item["id"]: item["line"] for item in review["findings"]}


@pytest.mark.parametrize("still_open", ["fixed", "not_fixed"])
async def test_an_incomplete_check_pauses_the_run_also_beside_a_high_finding(db, tmp_path, still_open):
    run, session, _root = await _looping(db, tmp_path)
    await _reviewed(db, run, CHECKED, {"verdict": "changes", "summary": "", "findings": [OTHER]})
    first = dict(run.context["review"])
    (ident,) = set(_lines(first)) - {"F1"}

    review = await _next_round(db, run, session, UNPROVEN, _says(**{ident: "fixed", "F1": still_open}))
    assert (run.status, run.pause_reason) == ("paused", "review_no_decision")
    assert review == first and run.node_state["pause"]["review_checks"]["status"] == "incomplete"
    reviewer = ScriptedReviewer(PASS)
    assert await run_due_reviews(db, model_factory=reviewer.factory, review_checks=CHECKED) == 0
    assert reviewer.tasks == []


async def test_a_partly_fixed_answer_does_not_rewrite_an_unproven_check_finding(db, tmp_path):
    run, session, root = await _looping(db, tmp_path)
    await _reviewed(db, run, CHECKED, {"verdict": "changes", "summary": "", "findings": [OTHER]})
    before = {item["id"]: item["fix"] for item in run.context["review"]["findings"]}
    (ident,) = set(before) - {"F1"}
    answer = _says(**{ident: "partly_fixed", "F1": "not_fixed"})
    answer["previous"][0]["remaining"] = "Only a comment is missing."
    review = await _next_round(db, run, session, _narrow(root), answer)
    assert {item["id"]: item["fix"] for item in review["findings"]} == before


async def test_a_narrower_base_from_the_host_proves_nothing(db, tmp_path):
    run, session, root = await _looping(db, tmp_path)
    await _reviewed(db, run, CHECKED)
    (ident,) = _lines(run.context["review"])
    review = await _next_round(db, run, session, _narrow(root), _says(**{ident: "fixed"}))
    assert (review["verdict"], _lines(review)) == ("changes", {ident: 2})


async def test_two_equal_findings_in_one_file_keep_their_own_ids(db, tmp_path):
    run, session, root = await _looping(db, tmp_path)
    twice = "def total(x):\n    return round(x)\n\ndef tax(x):\n    return round(x)\n"
    (root / "totals.py").write_text(twice)
    await _reviewed(db, run, CHECKED)
    first = _lines(run.context["review"])
    assert sorted(first.values()) == [2, 5] and len(first) == 2

    (root / "totals.py").write_text(f"# totals\n{twice}")
    review = await _next_round(db, run, session, CHECKED, _says(**dict.fromkeys(first, "fixed")))
    assert _lines(review) == {ident: line + 1 for ident, line in first.items()}
    assert [item["status"] for item in review["follow_up"]] == ["not_fixed", "not_fixed"]

    (root / "totals.py").write_text("def total(x):\n    return round(x)\n")
    review = await _next_round(db, run, session, CHECKED, _says(**dict.fromkeys(first, "not_fixed")))
    assert len(review["findings"]) == 1
    assert {review["findings"][0]["id"], review["dropped"][0]["id"]} == set(first)


async def test_the_reviewers_own_finding_stays_open_under_its_id_while_a_check_reports_it(db, tmp_path):
    run, session, root = await _looping(db, tmp_path)
    said = {"severity": "high", "file": "totals.py", "line": 2, "fix": FIX}
    await _reviewed(db, run, None, {"verdict": "changes", "summary": "", "findings": [said]})
    for narrow in (False, True):
        checks = _narrow(root) if narrow else CHECKED
        review = await _next_round(db, run, session, checks, _says(F1="fixed"))
        assert _lines(review) == {"F1": 2}
        assert review["follow_up"][0]["status"] == "not_fixed" and not review.get("dropped")


async def test_a_database_error_in_the_host_pauses_the_run(db, tmp_path):
    run, _session, _root = await _due(db, tmp_path)

    async def broken(db, run):
        db.add(WorkflowRunEvent(run_id=run.id, kind=None, detail={}))
        await db.flush()

    reviewer = ScriptedReviewer(PASS)
    assert await run_due_reviews(db, model_factory=reviewer.factory, review_checks=broken) == 1
    await db.refresh(run)
    assert (run.status, run.pause_reason, len(reviewer.tasks)) == ("paused", "review_no_decision", 1)
    assert "could not be loaded" in run.node_state["pause"]["message"]


async def _at_head(db, run):
    return ReviewChecks((RoundCheck(),), ("no-round",), run.context["pr_review"]["reviewed_sha"])


async def _pushed(db, tools, project_id, head, answer, host=_at_head):
    started = await start_review(db, project_id, pull_request_event(_payload(head), HEADERS), trigger=TRIGGER_WEBHOOK)
    assert await run_due_reviews(db, model_factory=ScriptedReviewer(answer).factory, review_checks=host) == 1
    run = await db.get(WorkflowRun, started.run_id)
    await db.refresh(run)
    return run, [call[1] for call in tools.calls if call[0] == "post_github_pull_request_review"][-1]


async def test_an_incremental_pull_request_pass_checks_the_whole_change(db, monkeypatch, tmp_path):
    clone, first = _origin(tmp_path)
    origin = tmp_path / "origin"
    tools = _tools(monkeypatch, clone)
    project_id, _record, _hook = await _workspace(db)
    run, _posted = await _pushed(db, tools, project_id, first, PASS)
    (finding,) = run.context["pr_review"]["open_findings"]
    ident = finding["id"]

    code = "def total(items):\n    subtotal = sum(items)\n    return round(subtotal)\n"
    second = _push(origin, clone, f"{code}\n\nRATE = 2\n")
    run, posted = await _pushed(db, tools, project_id, second, _says(**{ident: "fixed"}))
    facts = run.context["pr_review"]
    assert facts["incremental"]["from"] == first and run.context["base_sha"] == first
    assert run.context["review"]["review_checks"]["base_revision"] == facts["merge_base"] != first
    assert [item["id"] for item in facts["open_findings"]] == [ident]
    assert (posted["commit_status"]["state"], posted["comments"]) == ("failure", [])  # its thread is already there
