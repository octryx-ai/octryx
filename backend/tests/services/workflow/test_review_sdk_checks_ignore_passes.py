"""``@octryx ignore`` over several passes: it never closes a finding that is open, nor an equal one that came later."""

from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.services.pr_review_bot.starter import TRIGGER_WEBHOOK, start_review
from app.services.pull_request_events import pull_request_event
from app.services.workflow_runs.review.runner import run_due_reviews
from tests.pr_review_bot_flow_support import HEADERS, _no_background, _payload  # noqa: F401
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_review_sdk_checks import RoundCheck, _host
from tests.services.workflow.test_review_sdk_checks_ignore import CODE, GAP, SAID, _bot, _ignored, _issues
from tests.services.workflow.test_review_sdk_checks_rounds import _at_head, _pushed, _says
from tests.workflow_run_review_support import PASS, ScriptedReviewer

pytestmark = pytest.mark.usefixtures("scripted_pool")
ONCE_MORE = f"{CODE}{GAP}\n    return round(subtotal)\n"
ONLY_THE_NEW = ONCE_MORE.replace("round(subtotal)", "subtotal", 1)


def _said_on(line):
    return {**SAID, "findings": [{**SAID["findings"][0], "line": line}]}


def _open(run):
    return [(item["id"], item["line"]) for item in run.context["pr_review"].get("open_findings") or []]


async def test_a_reviewers_finding_beside_an_ignored_check_finding_stays_open(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, _said_on(1))
    assert await _ignored(db, project_id, run, "4712") == []  # the check's finding on line 3
    assert _open(run) == [("F1", 1)]
    for answer, amend in ((_says(F1="not_fixed"), False), (_said_on(1), True)):
        run, posted = await _pushed(db, tools, project_id, push(f"{CODE}\nLAST = {amend}\n", amend=amend), answer)
        assert _open(run) == [("F1", 1)]
        assert posted["commit_status"]["state"] == "failure"


async def test_a_reused_reviewer_id_is_not_closed_by_the_ignore_of_an_earlier_pass(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, SAID, _host())
    assert await _ignored(db, project_id, run) == ["success"]
    for text, answer in ((f"{CODE}{GAP}\n", _said_on(20)), (f"{CODE}{GAP}\nRATE = 2\n", _says(F1="not_fixed"))):
        run, posted = await _pushed(db, tools, project_id, push(text), answer, _host())
        assert _open(run) == [("F1", 20)]
        assert posted["commit_status"]["state"] == "failure"


@pytest.mark.parametrize("amend", [False, True])
@pytest.mark.parametrize("paused", [False, True])
async def test_an_ignore_that_stopped_fitting_does_not_come_back(db, monkeypatch, tmp_path, amend, paused):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    (ignored,) = _issues(run).values()
    assert await _ignored(db, project_id, run) == ["success"]

    host = _host(RoundCheck(), required=("no-round", "missing")) if paused else _at_head
    run, _posted = await _pushed(db, tools, project_id, push(ONCE_MORE, amend=amend), PASS, host)
    assert (run.status == "paused", len(_open(run))) == (paused, 0 if paused else 2)

    answer = PASS if amend or paused else _says(**{ident: "not_fixed" for ident, _line in _open(run)})
    run, posted = await _pushed(db, tools, project_id, push(ONLY_THE_NEW, amend=amend), answer)
    assert list(_issues(run).values()) == [ignored]  # one again, under the ignored one's id
    assert not run.context["pr_review"].get("ignored")
    assert posted["commit_status"]["state"] == "failure"


async def test_a_superseded_pass_also_ends_an_ignore_that_stopped_fitting(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    await _ignored(db, project_id, run)
    started = []

    async def start(text):
        event = pull_request_event(_payload(push(text, amend=True)), HEADERS)
        started.append((await start_review(db, project_id, event, trigger=TRIGGER_WEBHOOK)).run_id)

    async def newer_push():
        if len(started) == 1:
            await start(ONLY_THE_NEW)

    await start(ONCE_MORE)
    reviewer = ScriptedReviewer(PASS, PASS, during=newer_push)
    for _round in range(2):
        await run_due_reviews(db, model_factory=reviewer.factory, review_checks=_at_head)
    older, newer = [await db.get(WorkflowRun, run_id) for run_id in started]
    await db.refresh(older)
    await db.refresh(newer)
    assert older.context["pr_review"]["superseded_by"] == newer.id and len(_issues(older)) == 2
    assert newer.context["pr_review"]["posted"]["state"] == "failure" and len(_issues(newer)) == 1


async def test_an_ignore_ends_when_a_complete_check_no_longer_reports_its_finding(db, monkeypatch, tmp_path):
    tools, project_id, head, push = await _bot(db, monkeypatch, tmp_path)
    run, _posted = await _pushed(db, tools, project_id, head, PASS)
    await _ignored(db, project_id, run)
    states = []
    for text in (CODE.replace("round(subtotal)", "subtotal"), f"{GAP}\n{CODE}"):
        run, posted = await _pushed(db, tools, project_id, push(text), PASS)
        states.append(posted["commit_status"]["state"])
    assert states == ["success", "failure"]
