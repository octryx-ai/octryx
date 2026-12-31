"""A step that stops after its write was accepted sends nothing twice when it is entered again."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select, update

from app.models import Notification, User, WorkflowRun
from app.services.secure_work import lifecycle_transitions
from app.services.workflow_runs.actions import perform_action
from app.services.workflow_runs.bugs import report as bug_report
from app.services.workflow_runs.engine import resolve_current_node, restart_at
from app.services.workflow_runs.graph import PhasedNode
from app.services.workflow_runs.platform import dispatch as dispatch_module
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.platform.open_step import current_step, open_step
from app.services.workflow_runs.platform_actions import run_platform_action
from app.services.workflow_runs.teamwork import stories
from tests.conftest import _test_session_factory
from tests.phased_workflow_fixtures import PHASE, admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_story_split import _epic_run
from tests.test_workflow_run_jira_write_recovery import FakeJira
from tests.test_workflow_run_platform_actions import _definition, _item, _run

# committed_db: every commit is a real one, so another session sees what a pause or a crash leaves behind.
pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db, pytest.mark.usefixtures("scripted_pool")]
RELEASED = {"event": "released"}


@pytest.fixture
def fake(monkeypatch):
    fake = FakeJira(monkeypatch)
    for module in (dispatch_module, stories):
        monkeypatch.setattr(module, "dispatch_tool", fake.dispatch)
    return fake


class Moves:
    def __init__(self):
        self.made: list[str] = []
        self.error: BaseException | None = None

    async def __call__(self, db, *, to_state, **_kwargs):
        await db.commit()  # as the tracker write of a real move does
        error, self.error = self.error, None
        if error is not None:
            raise error
        self.made.append(to_state)
        return {"status": "applied"}


@pytest.fixture
def moves(monkeypatch):
    moves = Moves()
    monkeypatch.setattr(lifecycle_transitions, "auto_transition_work_item", moves)
    return moves


async def _set_active(db, active):
    await db.execute(update(User).where(User.id == (await admin_user(db)).id).values(is_active=active)
                     .execution_options(synchronize_session=False))


async def _stored(run):
    async with _test_session_factory() as other:
        return await other.get(WorkflowRun, run.id)


async def _notices(db, run):
    return await db.scalar(select(func.count()).select_from(Notification).where(
        Notification.link == f"/workflow-runs/{run.id}", Notification.type == "bug_released"))


async def _revoked_during_the_send(db, fake, *, item=None, fail=None):
    async def revoke():
        fake.before_answer = None
        await _set_active(db, False)

    item = item or await _item(db)
    fake.before_answer, fake.fail = revoke, fail  # Jira has the comment, its answer is still on the way
    run = await _run(db, _definition("bug.report", RELEASED), work_item_id=item.id)
    await db.commit()
    return run


async def _continue(db, run, action="continue"):
    await _set_active(db, True)
    await db.commit()
    await perform_action(db, run, user=await admin_user(db), body={"action": action, "k": 1})
    await db.commit()


async def _assert_reported_once(db, run, moves):
    stored = await _stored(run)
    assert (stored.status, stored.outcome, external_writes.writes(stored)) == ("completed", "done", {})
    assert (moves.made, await _notices(db, run)) == (["done"], 1)


async def test_a_report_revoked_during_its_send_pauses_and_comments_once(db, fake, moves):
    run = await _revoked_during_the_send(db, fake)
    stored = await _stored(run)
    assert (stored.status, stored.node_state["pause"]["code"]) == ("paused", "requester_access_revoked")
    assert (len(fake.comments), moves.made, await _notices(db, run)) == (1, [], 0)
    [intent] = external_writes.writes(stored).values()
    assert (intent["state"], intent["step"]) == ("delivered", "act") and intent["ref"] in fake.comments[0]
    await _continue(db, run)
    assert (len(fake.comments), fake.searches) == (1, [])
    await _assert_reported_once(db, run, moves)


async def test_a_second_revocation_on_the_resumed_step_still_comments_once(db, fake, moves, monkeypatch):
    run = await _revoked_during_the_send(db, fake)
    send_comment = bug_report._ticket_comment

    async def revoked_again(*args):
        noted = await send_comment(*args)
        await _set_active(db, False)
        return noted

    with monkeypatch.context() as patch:
        patch.setattr(bug_report, "_ticket_comment", revoked_again)
        await _continue(db, run)
    assert (run.status, len(fake.comments), moves.made) == ("paused", 1, [])
    await _continue(db, run)
    assert len(fake.comments) == 1
    await _assert_reported_once(db, run, moves)


async def test_an_unclear_send_found_by_a_revoked_step_is_kept_as_well(db, fake, moves, monkeypatch):
    item = await _item(db)
    fake.fail = "lost"
    run = await _run(db, _definition("bug.report", RELEASED), work_item_id=item.id)
    assert (run.status, run.pause_reason) == ("paused", "action_failed")
    send_comment = bug_report._ticket_comment

    async def then_revoked(*args):
        noted = await send_comment(*args)
        await _set_active(db, False)
        return noted

    with monkeypatch.context() as patch:
        patch.setattr(bug_report, "_ticket_comment", then_revoked)
        await _continue(db, run, "retry_action")
    assert (run.node_state["pause"]["code"], len(fake.searches)) == ("requester_access_revoked", 1)
    await _continue(db, run)
    assert (len(fake.comments), len(fake.searches)) == (1, 1)
    await _assert_reported_once(db, run, moves)


async def test_a_send_taken_over_from_an_ended_run_is_kept_by_the_revoked_step(db, fake, moves, monkeypatch):
    from app.services.workflow_runs.engine import published_phased_flow, start_phased_run

    item = await _item(db)
    fake.fail = "lost"
    first = await _run(db, _definition("bug.report", RELEASED), work_item_id=item.id)
    first.status = "stopped"
    flow, version = await published_phased_flow(db, first.workflow_key, first.project_id)
    send_comment = bug_report._ticket_comment

    async def then_revoked(*args):
        noted = await send_comment(*args)
        await _set_active(db, False)
        return noted

    with monkeypatch.context() as patch:
        patch.setattr(bug_report, "_ticket_comment", then_revoked)
        second = await start_phased_run(db, user=await admin_user(db), flow=flow, version=version, item=item,
                                        project_id=first.project_id, repository=None, branch=None, session=None)
    assert second.node_state["pause"]["code"] == "requester_access_revoked"
    await _continue(db, second)
    assert len(fake.comments) == 1
    await _assert_reported_once(db, second, moves)


async def test_a_new_text_after_the_pause_is_sent(db, fake, moves):
    run = await _revoked_during_the_send(db, fake)
    run.pull_request = {"merge_commit_sha": "abc1234"}
    await _continue(db, run)
    assert len(fake.comments) == 2 and "abc1234" in fake.comments[1]
    await _assert_reported_once(db, run, moves)


async def test_another_run_and_a_later_pass_send_their_own_comment(db, fake, moves):
    item = await _item(db)
    first = await _revoked_during_the_send(db, fake, item=item)
    await _set_active(db, True)
    second = await _run(db, _definition("bug.report", RELEASED), work_item_id=item.id)
    assert (second.outcome, len(fake.comments)) == ("done", 2)
    await _continue(db, first)
    assert (first.outcome, len(fake.comments)) == ("done", 2)
    await restart_at(db, first, "act", actor_id=None)  # the step had succeeded: this is a new report
    assert (first.outcome, len(fake.comments)) == ("done", 3)


async def _enter(db, run, action, params, entry):
    run.status, run.current_node_id, run.node_state = "running", "act", {"entry": entry}
    await db.commit()
    return await run_platform_action(db, run, PhasedNode("act", "platform_action", "Act",
                                                         {"action": action, "params": params}))


@pytest.mark.parametrize("error", [RuntimeError("the move failed"), asyncio.CancelledError()])
async def test_a_step_that_fails_or_crashes_after_its_comment_finds_it(db, fake, moves, error):
    item = await _item(db)
    run = await _run(db, _definition("jira.transition", {"work_state": "review"}), work_item_id=item.id)
    moves.made.clear()
    moves.error = error
    if isinstance(error, asyncio.CancelledError):
        with pytest.raises(asyncio.CancelledError):
            await _enter(db, run, "bug.report", RELEASED, 9)
        await db.rollback()
        await db.refresh(run)
    else:
        assert await _enter(db, run, "bug.report", RELEASED, 9) == "failed"
    assert await _enter(db, run, "bug.report", RELEASED, 10) == "succeeded"
    assert (len(fake.comments), moves.made, external_writes.writes(run)) == (1, ["done"], {})


async def test_a_story_that_could_not_be_stored_is_not_created_twice(db, fake, monkeypatch):
    _admin, _project, _epic, run = await _epic_run(db)

    async def broken(*_args):
        raise RuntimeError("not stored")

    with monkeypatch.context() as patch:
        patch.setattr(stories, "_insert_or_synced", broken)
        assert await _enter(db, run, "work.create_stories", {}, 9) == "failed"
    assert len(fake.issues) == 1
    assert await _enter(db, run, "work.create_stories", {}, 10) == "succeeded"
    assert len(fake.issues) == 2 and external_writes.writes(run) == {}


async def _not_reproducible(db, item):
    flow = _definition("bug.report", {"event": "cannot_reproduce"})
    flow["nodes"].insert(1, {"id": "work", "type": "phase", "label": "Reproduce", "config": PHASE})
    flow["edges"][0]["target_node_id"] = "work"
    flow["edges"].append({"id": "d", "source_node_id": "work", "target_node_id": "act"})
    run = await _run(db, flow, work_item_id=item.id)
    await resolve_current_node(db, run, None, actor_id=None)
    await db.commit()
    return run


@pytest.mark.parametrize(("fail", "comments", "searches"), [(None, 2, 0), ("lost", 1, 1)])
async def test_a_changed_plan_reports_again_but_looks_an_unclear_send_up(db, fake, moves, fail, comments, searches):
    async def revoke():
        fake.before_answer = None
        await _set_active(db, False)

    fake.before_answer, fake.fail = None if fail else revoke, fail
    run = await _not_reproducible(db, await _item(db))
    assert (run.status, run.current_node_id, len(fake.comments)) == ("paused", "act", 1)
    await _continue(db, run, "change_plan")
    assert (run.current_node_id, run.context["plan_changes"]) == ("work", 1)
    await resolve_current_node(db, run, None, actor_id=None)
    assert (run.outcome, len(fake.comments), len(fake.searches)) == ("done", comments, searches)
    assert (moves.made, external_writes.writes(run)) == (["clarification"], {})


async def test_a_changed_plan_forgets_only_delivered_comments(db, fake, moves):
    fake.fail = "lost"
    run = await _not_reproducible(db, await _item(db))
    sent = {"state": "delivered", "ref": "r", "step": "act", "receipt": {}}
    kept = {**external_writes.writes(run), "jira.comment:b": {**sent, "state": "not_sent"},
            **dict.fromkeys(("jira.issue:ticket", "jira.issue:story:a", "jira.link:PAY-1", "tool_step:act:a"), sent)}
    comments = dict.fromkeys(("jira.comment:a", "jira.round_comment:a", "scm_comment:a"), sent)
    run.context = {**run.context, external_writes.WRITES_KEY: {**kept, **comments}}
    await _continue(db, run, "change_plan")
    assert external_writes.writes(run) == kept


async def test_the_open_step_ends_for_tasks_it_started_and_covers_only_its_run():
    run, other = WorkflowRun(id="run-1"), WorkflowRun(id="run-2")
    ended = asyncio.Event()

    async def later():
        await ended.wait()
        return current_step(run)

    with open_step(run, "act"):
        task = asyncio.create_task(later())
        await asyncio.sleep(0)
        assert (current_step(run), current_step(other)) == ("act", None)
    ended.set()
    assert await task is None and current_step(run) is None
