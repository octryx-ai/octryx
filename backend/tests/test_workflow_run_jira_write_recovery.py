"""A Jira write of a run is sent once: a lost reply, a crash or a retry looks the write up before anything is resent."""

from __future__ import annotations

import asyncio
import re
from datetime import timedelta

import pytest
from sqlalchemy import update

from app.models import WorkflowRun
from app.services.workflow_runs.platform import external_writes, jira
from app.services.workflow_runs.platform.dispatch import read_outcome
from app.services.workflow_runs.records import WorkflowRunError
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_platform_actions import _definition, _item, _run

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
LOST = {"error": "Tool execution failed: ReadTimeout", "tool_execution": {"reason": "tool_exception"}}
REFUSED = {"error": "denied by policy", "tool_execution": {"reason": "policy_denied"}}
COMMENT = {"text_from": "work_item"}
ISSUE = {"issue_type": "Bug"}
FOLLOW_UP = {"issue_type": "Task", "follow_up": True}


class FakeJira:

    def __init__(self, monkeypatch):
        self.comments: list[str] = []
        self.issues: list[tuple[str, dict]] = []
        self.searches: list[str] = []
        self.fail: str | None = None
        self.search_fails = False
        self.before_answer = None
        monkeypatch.setattr(jira, "dispatch_tool", self.dispatch)

    async def dispatch(self, db, run, tool, arguments, *, capability_class):
        if tool == "search_jira_tickets":
            assert capability_class == "read_only"
            return read_outcome(self._search(arguments["jql"]))
        assert capability_class == "deliver"
        fail, self.fail = self.fail, None
        if fail in ("refused", "rejected"):
            return read_outcome(REFUSED if fail == "refused" else {"error": "bad field", "status_code": 400})
        if fail == "pending":
            return read_outcome({"approval_required": True, "approval_id": "a1", "approval_status": "pending"})
        if fail == "not_arrived":
            return read_outcome(LOST)
        answer = self._store(tool, arguments)
        if self.before_answer:
            await self.before_answer()
        if fail == "crash":
            raise asyncio.CancelledError
        return read_outcome(LOST if fail == "lost" else answer)

    def _store(self, tool, arguments):
        if tool == "add_jira_comment":
            self.comments.append(arguments["body"])
            return {"ticket_id": arguments["ticket_id"], "comment_id": "1", "status": "comment_added"}
        key = f"PAY-{900 + len(self.issues)}"
        self.issues.append((key, arguments))
        return {"ticket_id": key, "status": "created"}

    def _search(self, jql):
        self.searches.append(jql)
        if self.search_fails:
            return {"error": "Jira is down"}
        if label := re.search(r'labels = "([^"]+)"', jql):
            hits = [key for key, sent in self.issues if label.group(1) in sent["labels"]]
        else:
            ticket = re.search(r'key = "([^"]+)"', jql).group(1)
            needle = re.search(r'comment ~ "\\"([^"\\]+)\\""', jql).group(1)
            hits = [ticket] if any(needle in body for body in self.comments) else []
        return {"results": [{"ticket_id": key} for key in hits]}


@pytest.fixture
def fake(monkeypatch):
    return FakeJira(monkeypatch)


async def _ready(db, *, source_type="jira"):
    item = await _item(db, source_type=source_type)
    return await _run(db, _definition("jira.transition", {"work_state": "review"}), work_item_id=item.id)


def age_writes(run):
    writes = {slot: {**intent, "at": (external_writes.sent_at(intent) - timedelta(days=30)).isoformat()}
              for slot, intent in external_writes.writes(run).items()}
    run.context = {**run.context, external_writes.WRITES_KEY: writes}


async def test_a_comment_whose_reply_was_lost_is_found_and_never_sent_again(db, fake):
    run = await _ready(db)
    fake.fail = "lost"
    first = await jira.comment(db, run, COMMENT)
    assert (first.state, first.result["code"]) == ("failed", external_writes.UNCERTAIN_CODE)
    assert [intent["state"] for intent in external_writes.writes(run).values()] == ["uncertain"]
    again = await jira.comment(db, run, COMMENT)
    assert (again.ok, again.result["status"], len(fake.comments)) == (True, "reconciled", 1)
    assert external_writes.writes(run) == {}


async def test_a_crash_after_jira_accepted_leaves_a_committed_intent(db, fake):
    run = await _ready(db)
    fake.fail = "crash"
    with pytest.raises(asyncio.CancelledError):
        await jira.comment(db, run, COMMENT)
    await db.rollback()
    await db.refresh(run)
    assert [intent["state"] for intent in external_writes.writes(run).values()] == ["dispatching"]
    assert (await jira.comment(db, run, COMMENT)).ok and len(fake.comments) == 1


async def test_a_receipt_survives_the_rollback_of_the_step(db, fake):
    run = await _ready(db)
    assert (await jira.comment(db, run, COMMENT)).ok
    await db.rollback()  # the process ended before the step's own commit
    await db.refresh(run)
    assert (await jira.comment(db, run, COMMENT)).ok
    assert (len(fake.comments), fake.searches) == (1, [])


async def test_a_later_pass_may_send_the_same_comment_again(db, fake):
    run = await _ready(db)
    for _ in range(2):
        assert (await jira.comment(db, run, COMMENT)).ok
        await db.commit()
    assert len(fake.comments) == 2


async def test_an_empty_search_never_allows_a_resend_however_old_the_send_is(db, fake):
    run = await _ready(db)
    fake.fail = "not_arrived"
    await jira.comment(db, run, COMMENT)
    age_writes(run)
    for search_fails in (False, True, False):
        fake.search_fails = search_fails
        assert (await jira.comment(db, run, COMMENT)).result["code"] == external_writes.UNCERTAIN_CODE
    assert fake.comments == [] and len(external_writes.writes(run)) == 1


async def test_another_round_or_purpose_is_another_comment(db, fake):
    run = await _ready(db)
    for purpose, used in ((None, 1), ("retry", 1), ("retry", 2)):
        run.loop_counters = {"retry": {"used": used}}
        fake.fail = "not_arrived"
        await jira.comment(db, run, COMMENT, round_edge=purpose)
    assert (len(external_writes.writes(run)), fake.searches) == (3, [])


async def _bump(db, run):
    await db.execute(update(WorkflowRun).where(WorkflowRun.id == run.id).values(
        state_version=WorkflowRun.state_version + 1).execution_options(synchronize_session=False))
    await db.commit()


async def test_a_stale_worker_does_not_send(db, fake):
    run = await _ready(db)
    await db.commit()
    await _bump(db, run)
    with pytest.raises(WorkflowRunError, match="changed"):
        await jira.comment(db, run, COMMENT)
    assert fake.comments == []


async def test_a_claim_lost_after_the_intent_was_committed_sends_nothing(db, fake, monkeypatch):
    run = await _ready(db)
    commit, bumped = db.commit, []

    async def commit_then_move():
        await commit()
        if not bumped:
            bumped.append(True)
            await _bump(db, run)

    monkeypatch.setattr(db, "commit", commit_then_move)
    with pytest.raises(WorkflowRunError, match="changed"):
        await jira.comment(db, run, COMMENT)
    assert fake.comments == []
    assert [intent["state"] for intent in external_writes.writes(run).values()] == ["not_sent"]
    assert (await jira.comment(db, run, COMMENT)).ok and (len(fake.comments), fake.searches) == (1, [])


async def test_a_claim_lost_during_the_lookup_changes_nothing(db, fake, monkeypatch):
    run = await _ready(db)
    fake.fail = "lost"
    await jira.comment(db, run, COMMENT)
    await db.commit()
    dispatch = fake.dispatch

    async def moving(session, target, tool, arguments, *, capability_class):
        if tool == "search_jira_tickets":
            await _bump(db, run)
        return await dispatch(session, target, tool, arguments, capability_class=capability_class)

    monkeypatch.setattr(jira, "dispatch_tool", moving)
    with pytest.raises(WorkflowRunError, match="changed"):
        await jira.comment(db, run, COMMENT)
    assert len(external_writes.writes(run)) == 1 and len(fake.comments) == 1


@pytest.mark.parametrize(("fail", "reason"), [("refused", "denied by policy"), ("rejected", "bad field")])
async def test_a_definite_refusal_needs_no_reconciliation(db, fake, fail, reason):
    run = await _ready(db)
    fake.fail = fail
    refused = await jira.comment(db, run, COMMENT)
    assert (refused.state, refused.reason, external_writes.writes(run)) == ("failed", reason, {})
    assert (await jira.comment(db, run, COMMENT)).ok and fake.searches == []


async def test_an_approved_write_keeps_the_reference_the_person_approved(db, fake):
    run = await _ready(db)
    fake.fail = "pending"
    assert (await jira.comment(db, run, COMMENT)).state == "approval_pending"
    [intent] = external_writes.writes(run).values()
    assert (await jira.comment(db, run, COMMENT)).ok
    assert intent["ref"] in fake.comments[0] and fake.searches == []


async def test_a_created_issue_whose_reply_was_lost_is_adopted(db, fake):
    run = await _ready(db, source_type="manual")
    fake.fail = "lost"
    assert not (await jira.create_issue(db, run, ISSUE)).ok
    assert run.ticket_key is None
    assert (await jira.create_issue(db, run, {"issue_type": "Task"})).ok  # other parameters, still the run's one ticket
    assert (run.ticket_key, len(fake.issues)) == ("PAY-900", 1)


async def test_a_follow_up_issue_is_created_and_linked_once(db, fake):
    run = await _ready(db)
    fake.fail = "lost"
    assert not (await jira.create_issue(db, run, FOLLOW_UP)).ok
    assert (await jira.create_issue(db, run, FOLLOW_UP)).ok
    assert (run.context["follow_up_issue"], len(fake.issues)) == ("PAY-900", 1)
    assert fake.comments == ["Follow-up issue: PAY-900"] and external_writes.writes(run) == {}


async def test_a_new_run_adopts_the_issue_an_ended_run_could_not_confirm(db, fake):
    first = await _ready(db, source_type="manual")
    fake.fail = "lost"
    await jira.create_issue(db, first, ISSUE)
    second = await _run(db, _definition("jira.create_issue", ISSUE), work_item_id=first.work_item_id)
    assert (second.ticket_key, second.outcome, len(fake.issues)) == ("PAY-900", "done", 1)


async def test_a_run_changed_during_the_send_records_nothing_more(db, fake):
    run = await _ready(db)

    async def other_writer():
        await _bump(db, run)

    fake.before_answer = other_writer
    with pytest.raises(WorkflowRunError, match="changed"):
        await jira.comment(db, run, COMMENT)
    await db.rollback()
    await db.refresh(run)
    fake.before_answer = None
    assert (await jira.comment(db, run, COMMENT)).ok and len(fake.comments) == 1


@pytest.mark.parametrize("failure", ["lost", "refused"])
async def test_an_unconfirmed_link_does_not_complete_the_follow_up(db, fake, failure):
    from app.services.workflow_runs.platform.write_confirmation import confirmation_actions

    run = await _ready(db)

    async def fail_link():
        fake.before_answer = None
        fake.fail = failure

    fake.before_answer = fail_link
    assert not (await jira.create_issue(db, run, FOLLOW_UP)).ok
    assert not run.context.get("follow_up_linked")
    assert bool(await confirmation_actions(db, run)) == (failure == "lost")
    await db.commit()
    assert (await jira.create_issue(db, run, FOLLOW_UP)).ok
    assert run.context["follow_up_linked"] and len(fake.issues) == 1
    assert fake.comments == ["Follow-up issue: PAY-900"]
    assert not await confirmation_actions(db, run)
