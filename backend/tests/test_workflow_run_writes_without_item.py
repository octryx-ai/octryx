"""Runs without a Work item: an open write blocks the same step on the same target, and nothing unrelated."""

from __future__ import annotations

import uuid

import pytest

from app.models import User
from app.services.workflow_runs.actions import available_actions
from app.services.workflow_runs.platform import external_writes, jira, scm_comment
from app.services.workflow_runs.platform.write_confirmation import confirm_write
from app.services.workflow_runs.records import WorkflowRunError
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_external_writes import LOST, STEP, Target
from tests.test_workflow_run_jira_write_recovery import COMMENT, ISSUE, FakeJira
from tests.test_workflow_run_platform_actions import _definition, _run
from tests.test_workflow_run_scm_comment_recovery import BRANCH, REPOSITORY, SLOT, FakeBitbucket

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
APPLIED, NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"
UNCERTAIN = external_writes.UNCERTAIN_CODE
JIRA_PROJECT = {"jira_project_key": "PAY"}


@pytest.fixture
def fake(monkeypatch):
    return FakeJira(monkeypatch)


@pytest.fixture
def scm(monkeypatch):
    return FakeBitbucket(monkeypatch)


async def _bare(db, like=None, **fields):
    run = await _run(db, _definition("jira.transition", {"work_state": "review"}),
                     **({"project_id": like.project_id} if like else {}))
    run.status, run.current_node_id, run.context = "running", "act", {**run.context, **JIRA_PROJECT}
    if like is not None:
        like.status, run.workflow_key = "completed", like.workflow_key
    for name, value in fields.items():
        setattr(run, name, value)
    await db.commit()
    return run


async def _confirm(db, run, action, ref, said="looked at the target"):
    await confirm_write(db, run, user=await admin_user(db), action=action, statement=f"{ref} {said}")
    await db.commit()


async def _offers(db, run):
    offered = await available_actions(db, run, access="write", user=await admin_user(db))
    return {item["key"]: item for item in offered if item["key"] in (APPLIED, NOT_APPLIED)}


def _intent(run):
    [intent] = external_writes.writes(run).values()
    return intent


@pytest.mark.parametrize(("action", "sends"), [(APPLIED, 1), (NOT_APPLIED, 2)])
async def test_an_open_write_stops_the_next_run_until_a_person_settles_it(db, action, sends):
    target = Target(LOST)
    first = await _bare(db)
    await target.write(db, first)
    again = await _bare(db, first)
    stopped = await target.write(db, again)
    ref = _intent(first)["ref"]
    assert stopped.result["code"] == UNCERTAIN and ref in stopped.reason and len(target.sent) == 1
    assert (await _offers(db, again))[APPLIED]["input"]["default"].strip() == ref
    await _confirm(db, again, action, ref)
    assert (await target.write(db, again)).ok and len(target.sent) == sends
    assert await _offers(db, again) == {}


@pytest.mark.parametrize("change", ["slot", "workflow", "workspace", "no_workspace", "item"])
async def test_another_step_or_work_is_not_blocked(db, change):
    from tests.agent_definition_revision_fixtures import make_project
    from tests.test_workflow_run_platform_actions import _item

    target = Target(LOST)
    first = await _bare(db)
    await target.write(db, first)
    again = await _bare(db, first)
    if change == "workflow":
        again.workflow_key = "another"
    elif change == "workspace":
        again.project_id = (await make_project(db)).id
    elif change == "no_workspace":
        first.project_id = again.project_id = None
    elif change == "item":
        first.work_item_id = (await _item(db, project_id=first.project_id)).id
    await db.commit()
    assert (await target.write(db, again, "tool_step:other" if change == "slot" else STEP)).ok


async def test_a_run_is_not_offered_the_open_writes_it_does_not_wait_for(db):
    target = Target(LOST)
    first = await _bare(db)
    await target.write(db, first)
    other = await _bare(db, first)
    assert await _offers(db, other) == {}
    with pytest.raises(WorkflowRunError, match="unconfirmed"):
        await _confirm(db, other, NOT_APPLIED, _intent(first)["ref"])


async def test_another_persons_write_is_settled_only_by_its_requester_or_an_admin(db):
    from tests.phased_workflow_fixtures import join_workspace

    target = Target(LOST)
    first = await _bare(db)
    await target.write(db, first)
    name = f"u{uuid.uuid4().hex[:8]}"
    other = User(username=name, email=f"{name}@example.com", password_hash="x", is_active=True)
    db.add(other)
    await db.flush()
    await join_workspace(db, other, first.project_id)
    again = await _bare(db, first, requested_by=other.id)
    assert (await target.write(db, again)).result["code"] == UNCERTAIN
    with pytest.raises(WorkflowRunError) as refused:
        await confirm_write(db, again, user=other, action=APPLIED, statement=f"{_intent(first)['ref']} seen")
    assert refused.value.code == "run_read_only" and _intent(first)["state"] == "uncertain"


async def _scm_run(db, monkeypatch, text, like=None):
    async def run_text(*_args):
        return text

    monkeypatch.setattr(scm_comment, "run_text", run_text)
    return await _bare(db, like, repository=REPOSITORY, branch=BRANCH, pull_request={"id": 7})


@pytest.mark.parametrize(("text", "comments"), [("verdict one", 1), ("verdict two", 2)])
async def test_a_found_comment_answers_only_the_same_text(db, scm, monkeypatch, text, comments):
    first = await _scm_run(db, monkeypatch, "verdict one")
    scm.fail = "lost"
    await scm_comment.comment(db, first, COMMENT)
    again = await _scm_run(db, monkeypatch, text, first)
    assert (await scm_comment.comment(db, again, COMMENT)).ok
    assert len(scm.comments) == comments and text in scm.comments[-1][1]
    assert _intent(first)["state"] == "delivered"


async def test_a_later_pass_with_other_text_posts_it_once_the_first_is_found(db, scm, monkeypatch):
    run = await _scm_run(db, monkeypatch, "verdict one")
    scm.fail = "lost"
    await scm_comment.comment(db, run, COMMENT)

    async def other(*_args):
        return "verdict two"

    monkeypatch.setattr(scm_comment, "run_text", other)
    assert (await scm_comment.comment(db, run, COMMENT)).ok
    one, two = (text for _number, text in scm.comments)
    assert "verdict two" in two and one.rsplit(" ", 1)[1] != two.rsplit(" ", 1)[1]


async def test_a_confirmed_comment_never_stands_in_for_other_text(db, scm, monkeypatch):
    first = await _scm_run(db, monkeypatch, "verdict one")
    scm.fail = "not_arrived"
    await scm_comment.comment(db, first, COMMENT)
    again = await _scm_run(db, monkeypatch, "verdict two", first)
    assert (await scm_comment.comment(db, again, COMMENT)).result["code"] == UNCERTAIN
    await _confirm(db, again, APPLIED, _intent(first)["ref"])
    assert (await scm_comment.comment(db, again, COMMENT)).ok
    assert ["verdict two" in text for _number, text in scm.comments] == [True]


async def test_a_write_still_on_its_way_in_an_active_run_is_left_to_it(db, scm, monkeypatch):
    first = await _scm_run(db, monkeypatch, "verdict one")
    scm.fail = "lost"
    await scm_comment.comment(db, first, COMMENT)
    again = await _scm_run(db, monkeypatch, "verdict one", first)
    first.status = "running"
    first.context = {**first.context, external_writes.WRITES_KEY: {SLOT: {**_intent(first), "state": "dispatching"}}}
    await db.commit()
    version = first.state_version
    assert (await scm_comment.comment(db, again, COMMENT)).ok and len(scm.comments) == 1
    assert (_intent(first)["state"], first.state_version) == ("dispatching", version)


@pytest.mark.parametrize(("action", "said", "issues", "ticket"), [
    (APPLIED, "PAY-900 it is this one", 1, "PAY-900"), (NOT_APPLIED, "it is another case", 2, "PAY-901")])
async def test_a_found_issue_is_never_taken_over_without_a_person(db, fake, action, said, issues, ticket):
    first = await _bare(db)
    fake.fail = "lost"
    await jira.create_issue(db, first, ISSUE)
    again = await _bare(db, first)
    stopped = await jira.create_issue(db, again, ISSUE)
    assert (stopped.result["code"], again.ticket_key, len(fake.issues)) == (UNCERTAIN, None, 1)
    assert "PAY-900" in stopped.reason
    assert "does not have" not in (await _offers(db, again))[NOT_APPLIED]["label"]
    await _confirm(db, again, action, _intent(first)["ref"], said)
    assert (await jira.create_issue(db, again, ISSUE)).ok
    assert (again.ticket_key, len(fake.issues)) == (ticket, issues)
    assert _intent(first)["receipt"]["ticket_id"] == "PAY-900"  # the first run never creates it twice


@pytest.mark.parametrize("change", [
    {"title": "Another case"}, {"context": {**JIRA_PROJECT, "alert": {"fingerprint": "b"}}},
    {"context": {"jira_project_key": "OPS"}}, {"context": {**JIRA_PROJECT, "trigger_events": [{"id": "2"}]}}])
async def test_an_open_issue_of_another_subject_does_not_block(db, fake, change):
    first = await _bare(db)
    fake.fail = "not_arrived"
    await jira.create_issue(db, first, ISSUE)
    again = await _bare(db, first, **change)
    assert (await jira.create_issue(db, again, ISSUE)).ok and len(fake.issues) == 1


@pytest.mark.parametrize(("text", "comments"), [("wording one", 1), ("wording two", 2)])
async def test_a_found_ticket_comment_answers_only_the_same_text(db, fake, monkeypatch, text, comments):
    texts = iter(["wording one", text, text])

    async def run_text(*_args):
        return next(texts)

    monkeypatch.setattr(jira, "run_text", run_text)
    first = await _bare(db, ticket_key="PAY-1")
    fake.fail = "lost"
    await jira.comment(db, first, COMMENT)
    again = await _bare(db, first, ticket_key="PAY-1")
    assert (await jira.comment(db, again, COMMENT)).ok
    assert len(fake.comments) == comments and text in fake.comments[-1]
    other = await _bare(db, first, ticket_key="PAY-2")
    assert (await jira.comment(db, other, COMMENT)).ok and len(fake.comments) == comments + 1
