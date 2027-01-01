"""``@octryx ignore`` beside required checks: it closes the one finding it names and never stands in for a check."""

from __future__ import annotations

import pytest

from app.services.pr_review_bot import actions
from app.services.pr_review_bot.comment_events import CommentEvent
from app.services.pr_review_bot.ignore import ignore_finding
from app.services.pr_review_bot.starter import ALREADY_REVIEWED, TRIGGER_WEBHOOK, start_review
from app.services.pull_request_events import pull_request_event
from app.services.workflow_runs.review.runner import run_due_reviews
from tests.phased_workflow_fixtures import admin_user
from tests.pr_review_bot_flow_support import (  # noqa: F401
    HEADERS,
    _no_background,
    _origin,
    _payload,
    _tools,
    _workspace,
)
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_review_sdk_checks import RoundCheck, _host
from tests.services.workflow.test_review_sdk_checks_rounds import _pushed
from tests.test_pr_review_bot_incremental import _push
from tests.workflow_run_review_support import PASS, ScriptedReviewer

pytestmark = pytest.mark.usefixtures("scripted_pool")
CODE = "def total(items):\n    subtotal = sum(items)\n    return round(subtotal)\n"
SAID = {"verdict": "changes", "summary": "", "findings": [
    {"severity": "high", "file": "totals.py", "line": 3, "fix": "Name the currency."}]}
GAP = "\n".join(f"# {number}" for number in range(20))


async def _bot(db, monkeypatch, tmp_path):
    clone, head = _origin(tmp_path)
    tools = _tools(monkeypatch, clone, post_github_pull_request_review=[
        {"status": "posted", "inline_ids": [4711, 4712]}])
    project_id, _record, _hook = await _workspace(db)

    def push(text, **how):
        return _push(tmp_path / "origin", clone, text, **how)

    return tools, project_id, head, push


async def _ignored(db, project_id, run, comment_id="4711"):
    sent = []

    async def send(post, **_where):
        sent.append(post)

    event = CommentEvent(run.repository, run.context["pr_review"]["pr_id"], "c1", "ann", "ignore",
                         in_reply_to=comment_id, inline=True)
    assert await ignore_finding(db, project_id, event, "", (await admin_user(db)).id, "@ann", send) == "ignored"
    await db.refresh(run)
    return [post["commit_status"]["state"] for post in sent if "commit_status" in post]


def _issues(run):
    return {item["line"]: item["check_id"] for item in run.context["review"]["review_checks"]["issues"]}


@pytest.mark.parametrize("first", ["check", "reviewer"])
@pytest.mark.parametrize("configured", [
    {"required": ("no-round", "missing")}, {"required": ("no-round",), "expected_revision": "0" * 40}])
async def test_an_incomplete_check_after_an_ignore_pauses_and_posts_no_success(db, monkeypatch, tmp_path, first,
                                                                               configured):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    if first == "check":
        run, _posted = await _pushed(db, tools, project_id, head, PASS)
    else:
        run, _posted = await _pushed(db, tools, project_id, head, SAID, _host())
    assert await _ignored(db, project_id, run) == ["success"]  # that commit's own review was complete

    before, second = len(tools.calls), push(f"{CODE}\nRATE = 2\n")
    run, _posted = await _pushed(db, tools, project_id, second, SAID, _host(RoundCheck(), **configured))
    assert (run.status, run.pause_reason) == ("paused", "review_no_decision")
    assert "review_checks_incomplete" in run.node_state["pause"]["message"]
    posts = [call[1] for call in tools.calls[before:] if call[0] == "post_github_pull_request_review"]
    assert [post["commit_status"]["state"] for post in posts] == ["pending"]

    reviewer = ScriptedReviewer(PASS)
    again = await start_review(db, project_id, pull_request_event(_payload(second), HEADERS), trigger=TRIGGER_WEBHOOK)
    assert (again.outcome, again.run_id) == (ALREADY_REVIEWED, run.id)
    assert await run_due_reviews(db, model_factory=reviewer.factory, review_checks=_host()) == 0
    assert reviewer.tasks == []


async def test_a_stored_incomplete_review_is_neither_published_nor_turned_by_an_ignore(db, monkeypatch, tmp_path):
    tools, project_id, head, _push_ = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    review = run.context["review"]
    run.context = {**run.context, "review": {**review, "review_checks": {
        **review["review_checks"], "status": "incomplete", "reasons": ["revision is stale"]}}}
    await db.commit()
    assert await _ignored(db, project_id, run) == []
    before = len(tools.calls)
    outcome = await actions.publish(db, run, {})
    assert (outcome.ok, outcome.reason) == (False, "review_checks_incomplete: revision is stale")
    assert len(tools.calls) == before


async def test_an_ignored_check_finding_stays_closed_when_it_moves(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    assert await _ignored(db, project_id, run) == ["success"]
    run, posted = await _pushed(db, tools, project_id, push(f"{GAP}\n{CODE}"), PASS)
    assert list(_issues(run)) == [23]
    assert (posted["commit_status"]["state"], posted["comments"]) == ("success", [])


@pytest.mark.parametrize("gap", [GAP, "# next"])
async def test_an_ignore_does_not_pass_to_an_equal_finding_once_its_own_is_fixed(db, monkeypatch, tmp_path, gap):
    tools, project_id, _head, push = await _bot(db, monkeypatch, tmp_path)
    twice = f"{CODE}{gap}\n    return round(subtotal)\n"
    run, posted = await _pushed(db, tools, project_id, push(twice), PASS)
    assert len(posted["comments"]) == 2
    (first, _), (second, _) = sorted(_issues(run).items())
    ignored = _issues(run)[first]
    assert await _ignored(db, project_id, run) == []  # the other one still blocks

    fixed = push(twice.replace("round(subtotal)", "subtotal", 1), amend=True)
    run, posted = await _pushed(db, tools, project_id, fixed, PASS)
    assert "force push" in run.context["pr_review"]["incremental"]["full_because"]
    assert _issues(run) == {second: ignored}  # the ignored one's id now names the other
    assert posted["commit_status"]["state"] == "failure"
    assert [comment["line"] for comment in posted["comments"]] == [second]


async def test_an_ignore_does_not_pass_to_an_equal_finding_added_above_it(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    await _ignored(db, project_id, run)
    run, posted = await _pushed(db, tools, project_id, push(f"{CODE}{GAP}\n{CODE}", amend=True), PASS)
    assert posted["commit_status"]["state"] == "failure" and len(posted["comments"]) == 2
    # Ignoring one of them again leaves the other blocking, although its id was ignored before.
    assert await _ignored(db, project_id, run, "4712") == []
    assert await _ignored(db, project_id, run, "4711") == ["success"]


async def test_equal_findings_that_stay_in_place_keep_their_ignores(db, monkeypatch, tmp_path):
    tools, project_id, _head, push = await _bot(db, monkeypatch, tmp_path)
    twice = f"{CODE}{GAP}\n    return round(subtotal)\n"
    run, _posted = await _pushed(db, tools, project_id, push(twice), PASS)
    assert await _ignored(db, project_id, run) == []
    assert await _ignored(db, project_id, run, "4712") == ["success"]
    run, posted = await _pushed(db, tools, project_id, push(f"{twice}RATE = 2\n", amend=True), PASS)
    assert len(_issues(run)) == 2
    assert (posted["commit_status"]["state"], posted["comments"]) == ("success", [])
