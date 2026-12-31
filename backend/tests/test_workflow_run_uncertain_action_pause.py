"""A typed action that may have written pauses its run at the step, whatever its ``failed`` exit is."""

from __future__ import annotations

import pytest

from app.services.workflow_runs.actions import available_actions, perform_action
from app.services.workflow_runs.engine import published_phased_flow, start_phased_run
from app.services.workflow_runs.graph import PhasedNode
from app.services.workflow_runs.platform import dispatch as dispatch_module
from app.services.workflow_runs.platform import external_writes, scm_comment
from app.services.workflow_runs.platform.dispatch import ToolOutcome
from app.services.workflow_runs.platform_actions import WAIT, run_platform_action
from app.services.workflow_runs.sources import FLOW_ACTIONS
from app.services.workflow_runs.teamwork import stories
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_story_split import _epic_run
from tests.test_workflow_run_jira_write_recovery import COMMENT, FOLLOW_UP, ISSUE, FakeJira
from tests.test_workflow_run_platform_actions import _definition, _item, _run
from tests.test_workflow_run_scm_comment_recovery import BRANCH, REPOSITORY, FakeBitbucket

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
APPLIED, NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"
FIXED = {"event": "fixed"}


@pytest.fixture
def fake(monkeypatch):
    fake = FakeJira(monkeypatch)
    for module in (stories, dispatch_module):
        monkeypatch.setattr(module, "dispatch_tool", fake.dispatch)
    return fake


async def _act(db, run, action, reason=""):
    await perform_action(db, run, user=await admin_user(db), body={"action": action, "reason": reason})


def _open(run):
    [intent] = [intent for intent in external_writes.writes(run).values() if intent["state"] == "uncertain"]
    return intent["ref"]


def _assert_paused(run):
    assert (run.status, run.pause_reason, run.outcome, run.current_node_id) == ("paused", "action_failed", None, "act")
    assert run.node_state["pause"]["action_node_id"] == "act" and "act" not in run.context.get("actions", {})


@pytest.mark.parametrize(("action", "params", "source_type"), [
    ("jira.comment", COMMENT, "jira"), ("jira.create_issue", ISSUE, "manual"),
    ("jira.create_issue", FOLLOW_UP, "jira"), ("bug.report", FIXED, "jira")])
async def test_an_unproven_jira_write_pauses_until_a_person_settles_it(db, fake, action, params, source_type):
    item = await _item(db, source_type=source_type)
    fake.fail = "not_arrived"
    run = await _run(db, _definition(action, params), work_item_id=item.id)
    _assert_paused(run)
    await _act(db, run, "retry_action")
    _assert_paused(run)
    offered = {entry["key"] for entry in await available_actions(db, run, access="write", user=await admin_user(db))}
    assert {APPLIED, NOT_APPLIED, "retry_action"} <= offered and not fake.comments and not fake.issues
    await _act(db, run, NOT_APPLIED, f"{_open(run)} looked at the project")
    await _act(db, run, "retry_action")
    assert (run.status, run.outcome) == ("completed", "done")
    assert len(fake.issues) == (action == "jira.create_issue")


async def test_a_found_write_continues_on_the_succeeded_route(db, fake):
    item = await _item(db)
    fake.fail = "lost"
    run = await _run(db, _definition("jira.comment", COMMENT), work_item_id=item.id)
    _assert_paused(run)
    await _act(db, run, "retry_action")
    assert (run.outcome, len(fake.comments)) == ("done", 1)


async def test_a_proven_refusal_still_takes_the_failed_route(db, fake):
    item = await _item(db)
    fake.fail = "rejected"
    run = await _run(db, _definition("jira.comment", COMMENT), work_item_id=item.id)
    assert (run.outcome, run.context["actions"]["act"]["result"]) == ("blocked", "failed")


async def test_an_unproven_pull_request_comment_pauses(db, monkeypatch):
    scm = FakeBitbucket(monkeypatch)
    scm.fail = "not_arrived"

    async def run_text(*_args):
        return "verdict"

    monkeypatch.setattr(scm_comment, "run_text", run_text)
    item = await _item(db)
    run = await _run(db, _definition("scm.comment", COMMENT), work_item_id=item.id, repository=REPOSITORY,
                     branch=BRANCH)
    _assert_paused(run)


async def _step(db, run, action, params=None):
    run.status, run.current_node_id, run.node_state = "running", "act", {"entry": 9}
    node = PhasedNode("act", "platform_action", "Act", {"action": action, "params": params or {}})
    return await run_platform_action(db, run, node)


async def test_an_unproven_story_pauses(db, fake):
    _admin, _project, _epic, run = await _epic_run(db)
    fake.fail = "not_arrived"
    assert await _step(db, run, "work.create_stories") == WAIT
    _assert_paused(run)
    ref = _open(run)
    await _act(db, run, APPLIED, f"{ref} PAY-41 seen under the epic")
    assert await _step(db, run, "work.create_stories") == "succeeded"
    assert run.context["stories"] == ["PAY-41", "PAY-900"]


async def test_a_flow_action_pauses_as_well(db, monkeypatch):
    async def unproven(*_args):
        return ToolOutcome("failed", {"code": external_writes.UNCERTAIN_CODE}, "no answer"), "failed"

    monkeypatch.setitem(FLOW_ACTIONS, "source.list", unproven)
    run = await _run(db, _definition("jira.transition", {"work_state": "review"}))
    assert await _step(db, run, "source.list") == WAIT and run.status == "paused"


async def test_a_later_run_without_a_work_item_stays_confirmable(db, fake, monkeypatch):
    context = {"jira_project_key": "PAY"}
    fake.fail = "lost"
    first = await _run(db, _definition("jira.create_issue", ISSUE), context=context)
    _assert_paused(first)
    first.status = "stopped"
    flow, version = await published_phased_flow(db, first.workflow_key, first.project_id)
    second = await start_phased_run(db, user=await admin_user(db), flow=flow, version=version, context=context,
                                    project_id=first.project_id, item=None, repository=None, branch=None, session=None)
    _assert_paused(second)
    [intent] = external_writes.writes(first).values()
    await _act(db, second, APPLIED, f"{intent['ref']} PAY-900 it is this one")
    await _act(db, second, "retry_action")
    assert (second.outcome, second.ticket_key, len(fake.issues)) == ("done", "PAY-900", 1)
