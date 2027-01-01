"""Bug reports, story tickets and the documentation follow-up: a Jira write with a lost reply is never sent twice."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.models import Notification
from app.models.runtime.secure_work import WorkItem
from app.services.workflow_runs.bugs import report as bug_report
from app.services.workflow_runs.documentation import followup_exception, s1_graph
from app.services.workflow_runs.platform import dispatch as dispatch_module
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.teamwork import stories
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_story_split import _epic_run
from tests.test_workflow_run_jira_write_recovery import FakeJira, _ready, age_writes

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
FIXED = {"event": "fixed"}


@pytest.fixture
def fake(monkeypatch):
    fake = FakeJira(monkeypatch)
    for module in (stories, dispatch_module):
        monkeypatch.setattr(module, "dispatch_tool", fake.dispatch)
    return fake


async def _crash(db, run, step):
    with pytest.raises(asyncio.CancelledError):
        await step()
    await db.rollback()
    await db.refresh(run)


def _states(run):
    return [intent["state"] for intent in external_writes.writes(run).values()]


async def test_a_bug_report_interrupted_after_jira_accepted_comments_once(db, fake):
    run = await _ready(db)
    fake.fail = "crash"
    await _crash(db, run, lambda: bug_report.report(db, run, FIXED))
    assert _states(run) == ["dispatching"]
    outcome = await bug_report.report(db, run, FIXED)
    assert (outcome.ok, outcome.result["jira"], len(fake.comments)) == (True, "commented", 1)


async def test_a_bug_report_whose_step_was_rolled_back_comments_once(db, fake):
    run = await _ready(db)
    assert (await bug_report.report(db, run, FIXED)).ok
    await db.rollback()
    await db.refresh(run)
    assert (await bug_report.report(db, run, FIXED)).ok
    assert len(fake.comments) == 1


async def test_an_unproven_bug_report_moves_and_announces_nothing_yet(db, fake):
    run = await _ready(db)
    fake.fail = "lost"
    outcome = await bug_report.report(db, run, FIXED)
    assert (outcome.ok, outcome.result["code"]) == (False, external_writes.UNCERTAIN_CODE)
    assert _states(run) == ["uncertain"] and len(fake.comments) == 1
    assert (await db.execute(select(Notification.id).where(Notification.user_id == run.requested_by))).all() == []
    assert (await bug_report.report(db, run, FIXED)).ok and len(fake.comments) == 1


async def _stories_of(db, epic):
    return list((await db.execute(select(WorkItem.source_key).where(WorkItem.epic_key == epic.source_key).order_by(
        WorkItem.source_key))).scalars())


async def test_a_story_whose_reply_was_lost_is_adopted(db, fake):
    _admin, _project, epic, run = await _epic_run(db)
    fake.fail = "lost"
    first = await stories.create_stories(db, run, {})
    assert (first.ok, first.result["code"]) == (False, external_writes.UNCERTAIN_CODE)
    assert (await stories.create_stories(db, run, {})).ok
    assert len(fake.issues) == 2 and run.context["stories"] == ["PAY-900", "PAY-901"]
    assert await _stories_of(db, epic) == ["PAY-900", "PAY-901"] and external_writes.writes(run) == {}


async def test_a_crash_at_the_second_story_keeps_the_first(db, fake):
    _admin, _project, epic, run = await _epic_run(db)

    async def crash_at_the_second():
        if len(fake.issues) == 2:
            raise asyncio.CancelledError

    fake.before_answer = crash_at_the_second
    await _crash(db, run, lambda: stories.create_stories(db, run, {}))
    fake.before_answer = None
    assert run.context[stories.PROGRESS_KEY]["created"] == {"Design system and app shell": "PAY-900"}
    assert (await stories.create_stories(db, run, {})).ok
    assert len(fake.issues) == 2 and await _stories_of(db, epic) == ["PAY-900", "PAY-901"]


@pytest.mark.parametrize("fail", ["lost", "crash"])
async def test_a_story_the_sync_imported_first_does_not_end_the_split_early(db, fake, fail):
    _admin, project, epic, run = await _epic_run(db)
    epic_key, project_id = epic.source_key, project.id
    fake.fail = fail
    if fail == "crash":
        await db.commit()
        await _crash(db, run, lambda: stories.create_stories(db, run, {}))
    else:
        await stories.create_stories(db, run, {})
    db.add(WorkItem(source_type="jira", source_instance="cloud", source_key="PAY-900", title="Synced",
                    epic_key=epic_key, project_id=project_id, work_state="intake"))
    await db.commit()
    outcome = await stories.create_stories(db, run, {})
    assert (outcome.result["status"], outcome.result["stories"]) == ("created", ["PAY-900", "PAY-901"])
    assert len(fake.issues) == 2


async def _follow_up_run(db):
    run = await _ready(db)
    s1_graph.set_facts(run, followup={
        "purpose": "rejection", "reason": "wrong total", "decision_id": "d1",
        "authorised": {"project_key": "PAY", "issue_type": "Task", "summary": "Follow-up", "description": "Why"}})
    await db.commit()
    return run


@pytest.mark.parametrize("fail", ["lost", "crash"])
async def test_a_documentation_follow_up_is_created_once(db, fake, fail):
    run = await _follow_up_run(db)
    fake.fail = fail
    if fail == "crash":
        await _crash(db, run, lambda: followup_exception.followup_create(db, run))
    else:
        first = await followup_exception.followup_create(db, run)
        assert first.result["code"] == external_writes.UNCERTAIN_CODE
    outcome = await followup_exception.followup_create(db, run)
    assert outcome.ok and s1_graph.facts(run)["followup"]["created"]["key"] == "PAY-900"
    assert len(fake.issues) == 1 and external_writes.writes(run) == {}


async def test_an_empty_lookup_never_authorizes_another_follow_up(db, fake):
    run = await _follow_up_run(db)
    fake.fail = "not_arrived"
    await followup_exception.followup_create(db, run)
    assert not (await followup_exception.followup_create(db, run)).ok and fake.issues == []
    age_writes(run)
    assert (await followup_exception.followup_create(db, run)).result["code"] == external_writes.UNCERTAIN_CODE
    assert not fake.issues and len(external_writes.writes(run)) == 1


async def test_a_second_rejection_gets_its_own_follow_up(db, fake):
    run = await _follow_up_run(db)
    fake.fail = "lost"
    await followup_exception.followup_create(db, run)
    followup = s1_graph.facts(run)["followup"]
    s1_graph.set_facts(run, followup={**followup, "decision_id": "d2"})
    assert (await followup_exception.followup_create(db, run)).ok
    assert s1_graph.facts(run)["followup"]["created"]["key"] == "PAY-901"
