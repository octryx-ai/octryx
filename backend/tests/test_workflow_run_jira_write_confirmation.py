"""A write Jira cannot confirm is released only by an authorized person who names it and says how it was checked."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import User, WorkflowRunEvent
from app.services.workflow_runs.actions import available_actions, perform_action
from app.services.workflow_runs.platform import external_writes, jira
from app.services.workflow_runs.records import WorkflowRunError
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_jira_write_recovery import COMMENT, ISSUE, FakeJira, _ready, age_writes

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
APPLIED, NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"


@pytest.fixture
def fake(monkeypatch):
    return FakeJira(monkeypatch)


async def _open(db, fake, *, issue=False, fail="not_arrived"):
    run = await _ready(db, source_type="manual" if issue else "jira")
    run.status = "running"  # the step's run is still active while its write is open
    fake.fail = fail
    await (jira.create_issue(db, run, ISSUE) if issue else jira.comment(db, run, COMMENT))
    [intent] = external_writes.writes(run).values()
    return run, intent["ref"], await admin_user(db)


async def _confirm(db, run, user, action, reason):
    await perform_action(db, run, user=user, body={"action": action, "reason": reason})


async def test_a_confirmed_absence_allows_one_resend_with_the_same_reference(db, fake):
    run, ref, admin = await _open(db, fake)
    offered = {item["key"]: item for item in await available_actions(db, run, access="write", user=admin)}
    assert offered[NOT_APPLIED]["input"]["default"].strip() == ref and APPLIED in offered
    await _confirm(db, run, admin, NOT_APPLIED, f"{ref} read every comment of the ticket")
    assert (await jira.comment(db, run, COMMENT)).ok
    assert len(fake.comments) == 1 and ref in fake.comments[0]
    events = (await db.execute(select(WorkflowRunEvent).where(
        WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind == external_writes.EVENT_WRITE))).scalars().all()
    [confirmed] = [event for event in events if event.detail["state"] == "confirmed_not_applied"]
    assert (confirmed.actor_id, confirmed.detail["evidence"]) == (admin.id, "read every comment of the ticket")
    assert NOT_APPLIED not in {item["key"] for item in await available_actions(db, run, access="write", user=admin)}


async def test_a_confirmed_comment_is_never_sent_again(db, fake):
    run, ref, admin = await _open(db, fake)
    await _confirm(db, run, admin, APPLIED, f"{ref} seen on the ticket")
    assert (await jira.comment(db, run, COMMENT)).ok and fake.comments == []


async def test_a_confirmed_issue_names_its_key(db, fake):
    run, ref, admin = await _open(db, fake, issue=True)
    with pytest.raises(WorkflowRunError, match="issue key"):
        await _confirm(db, run, admin, APPLIED, f"{ref} seen on the board")
    await _confirm(db, run, admin, APPLIED, f"{ref} PAY-41 seen on the board")
    assert (await jira.create_issue(db, run, ISSUE)).ok
    assert (run.ticket_key, fake.issues) == ("PAY-41", [])


@pytest.mark.parametrize("reason", ["", "{ref}", "octryxother looked", "looked"])
async def test_a_confirmation_needs_the_reference_and_evidence(db, fake, reason):
    run, ref, admin = await _open(db, fake)
    with pytest.raises(WorkflowRunError) as refused:
        await _confirm(db, run, admin, NOT_APPLIED, reason.replace("{ref}", ref))
    assert refused.value.status_code == 422
    assert [intent["state"] for intent in external_writes.writes(run).values()] == ["uncertain"]


async def test_a_write_that_may_still_be_in_flight_is_not_released(db, fake):
    run, ref, admin = await _open(db, fake)
    [(slot, intent)] = external_writes.writes(run).items()
    run.context = {**run.context, external_writes.WRITES_KEY: {slot: {**intent, "state": "dispatching"}}}
    with pytest.raises(WorkflowRunError) as refused:
        await _confirm(db, run, admin, NOT_APPLIED, f"{ref} looked")
    assert refused.value.code == "external_write_in_progress"
    age_writes(run)
    await _confirm(db, run, admin, NOT_APPLIED, f"{ref} looked")


async def test_only_the_requester_or_an_admin_confirms(db, fake):
    from app.services.workflow_runs.platform.write_confirmation import confirm_write

    run, ref, _admin = await _open(db, fake)
    name = f"u{uuid.uuid4().hex[:8]}"
    other = User(username=name, email=f"{name}@example.com", password_hash="x")
    db.add(other)
    await db.flush()
    with pytest.raises(WorkflowRunError) as refused:
        await confirm_write(db, run, user=other, action=NOT_APPLIED, statement=f"{ref} looked")
    assert refused.value.status_code == 403


async def test_a_later_run_waits_for_the_ended_runs_ticket_until_it_is_confirmed(db, fake):
    from tests.test_workflow_run_platform_actions import _definition, _run

    first, ref, admin = await _open(db, fake, issue=True)
    first.status = "completed"
    age_writes(first)
    second = await _run(db, _definition("jira.create_issue", ISSUE), work_item_id=first.work_item_id)
    assert (second.status, second.outcome, second.ticket_key, fake.issues) == ("paused", None, None, [])
    assert NOT_APPLIED in {item["key"] for item in await available_actions(db, second, access="write", user=admin)}
    await _confirm(db, second, admin, NOT_APPLIED, f"{ref} no such issue in the project")
    assert (await jira.create_issue(db, second, ISSUE)).ok and len(fake.issues) == 1


@pytest.mark.parametrize(("action", "said", "sends"), [(APPLIED, "seen on the ticket", 0),
                                                       (NOT_APPLIED, "read every comment", 1)])
async def test_a_round_comment_is_settled_by_a_person(db, fake, action, said, sends):
    run = await _ready(db)
    run.status = "running"
    fake.fail = "not_arrived"
    await jira.comment(db, run, COMMENT, round_edge="retry")
    [intent] = external_writes.writes(run).values()
    admin = await admin_user(db)
    offered = {item["key"]: item for item in await available_actions(db, run, access="write", user=admin)}
    assert offered[APPLIED]["label"] == "Jira has the comment"
    await _confirm(db, run, admin, action, f"{intent['ref']} {said}")
    assert (await jira.comment(db, run, COMMENT, round_edge="retry")).ok and len(fake.comments) == sends


async def test_the_step_a_run_waits_for_is_offered_before_a_round_comment(db, fake):
    run = await _ready(db)
    run.status = "running"
    for edge in ("retry", None):
        fake.fail = "not_arrived"
        await jira.comment(db, run, COMMENT, round_edge=edge)
    waiting = next(intent["ref"] for slot, intent in external_writes.writes(run).items()
                   if slot.startswith("jira.comment:"))
    offered = {item["key"]: item for item in await available_actions(db, run, access="write",
                                                                    user=await admin_user(db))}
    assert offered[APPLIED]["input"]["default"].strip() == waiting


async def test_a_documentation_follow_up_is_confirmed_with_its_issue_key(db, fake):
    run = await _ready(db)
    run.status = "running"
    slot = "jira.issue:documentation_follow_up:abc"
    run.context = {**run.context, external_writes.WRITES_KEY: {
        slot: {"state": "uncertain", "ref": "octryxabc", "at": "2026-01-01T00:00:00"}}}
    admin = await admin_user(db)
    with pytest.raises(WorkflowRunError, match="issue key"):
        await _confirm(db, run, admin, APPLIED, "octryxabc seen on the board")
    await _confirm(db, run, admin, APPLIED, "octryxabc PAY-41 seen on the board")
    assert external_writes.writes(run)[slot]["receipt"]["ticket_id"] == "PAY-41"
