"""More than one page of candidates never hides a decision: checks come before the cap, urgency before recency."""

from __future__ import annotations

import copy
import uuid
from datetime import timedelta

import pytest

from app.models import (
    Approval,
    ClarificationQuestion,
    DeviceJob,
    DeviceJobApproval,
    Project,
    Session,
    User,
    WorkflowRunSession,
)
from app.services.attention import personal
from app.services.attention.personal import personal_queue
from app.services.workflow_runs.records import new_chat_session, start_run
from app.services.workflow_runs.states import WAITING_CONFIRMATION
from app.time_utils import utc_now
from tests.phased_workflow_fixtures import publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_personal_priorities import DEFINITION, _add, _gate, _item, _run, _team

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]

MANY = personal.MAX_SCAN + 5
OLD = timedelta(days=30)


async def _queue(db, user: User, workspace_id: str) -> tuple[list[str], bool]:
    await db.flush()
    queue = await personal_queue(db, user, workspace_id)
    return [card["id"] for card in queue["items"]], queue["truncated"]


async def _thread(db, workspace_id: str, user: User) -> Session:
    return await _add(db, Session(user_id=user.id, project_id=workspace_id))


def _question(thread: Session, **values) -> ClarificationQuestion:
    return ClarificationQuestion(**{
        "session_id": thread.id, "project_id": thread.project_id, "status": "open", "question_id": uuid.uuid4().hex,
        "question_text": "Which branch?", "requested_by": thread.user_id, **values})


def _approval(thread: Session, **values) -> Approval:
    return Approval(**{"session_id": thread.id, "requested_by": thread.user_id, "status": "pending",
                       "action": "jira.write", **values})


async def _job(db, workspace_id: str, owner: User, thread: Session) -> DeviceJob:
    return await _add(db, DeviceJob(owner_user_id=owner.id, session_id=thread.id, workspace_id=workspace_id,
                                    folder="/work", profile="standard"))


def _device_approval(job: DeviceJob, **values) -> DeviceJobApproval:
    return DeviceJobApproval(**{"request_id": uuid.uuid4().hex, "job_id": job.id, "owner_user_id": job.owner_user_id,
                                "tool": "Bash", "expires_at": utc_now() + timedelta(hours=1), **values})


async def test_an_old_own_decision_survives_many_newer_running_runs(db):
    workspace_id, user, _other = await _team(db)
    gate = await _gate(db, workspace_id, user)
    gate.updated_at = utc_now() - OLD
    for _ in range(MANY):
        await _run(db, workspace_id, user, "running")
    ids, truncated = await _queue(db, user, workspace_id)
    assert ids[0] == f"run:{gate.id}" and len(ids) == personal.MAX_ITEMS and truncated is True


async def test_an_assigned_decider_finds_an_old_run_behind_many_undecidable_ones(db):
    workspace_id, user, other = await _team(db)
    definition = copy.deepcopy(DEFINITION)
    definition["nodes"][1]["config"]["decider"] = "item_owner"
    item = await _item(db, workspace_id, user.username)
    run = await start_run(db, user=other, workflow_key=await publish_phased(db, definition), project_id=workspace_id,
                          work_item_id=item.id, session=await new_chat_session(db, other, workspace_id))
    assert user.id not in (run.requested_by, run.responsible_user_id)
    run.updated_at = utc_now() - OLD
    for _ in range(MANY):
        await _run(db, workspace_id, other, "waiting", waiting_kind=WAITING_CONFIRMATION)
    # The runs this person cannot decide are no omission either.
    assert await _queue(db, user, workspace_id) == ([f"run:{run.id}"], False)


async def test_many_runs_of_one_item_do_not_hide_another_run(db):
    workspace_id, user, _other = await _team(db)
    item = await _item(db, workspace_id)
    for _ in range(MANY):
        await _run(db, workspace_id, user, "paused", work_item_id=item.id)
    alone = await _run(db, workspace_id, user, "running", updated_at=utc_now() - OLD)
    ids, truncated = await _queue(db, user, workspace_id)
    assert len(ids) == 2 and ids[1] == f"run:{alone.id}" and truncated is False


async def test_the_question_that_expires_first_leads_many_newer_ones(db):
    workspace_id, user, _other = await _team(db)
    thread, now = await _thread(db, workspace_id, user), utc_now()
    urgent = await _add(db, _question(thread, created_at=now - OLD, expires_at=now + timedelta(minutes=5)))
    later = await _add(db, _question(thread, created_at=now - OLD, expires_at=now + timedelta(hours=5)))
    db.add_all([_question(thread, created_at=now) for _ in range(MANY)])
    ids, truncated = await _queue(db, user, workspace_id)
    assert ids[:2] == [f"question:{urgent.id}", f"question:{later.id}"]
    assert len(ids) == personal.MAX_ITEMS and truncated is True


async def test_expired_decisions_neither_show_nor_count(db):
    workspace_id, user, _other = await _team(db)
    thread, now = await _thread(db, workspace_id, user), utc_now()
    job = await _job(db, workspace_id, user, thread)
    question = await _add(db, _question(thread, created_at=now - OLD))
    device = await _add(db, _device_approval(job, created_at=now - OLD))
    past = now - timedelta(minutes=1)
    db.add_all([_question(thread, expires_at=past) for _ in range(MANY)])
    db.add_all([_device_approval(job, expires_at=past) for _ in range(MANY)])
    assert await _queue(db, user, workspace_id) == (
        [f"device_approval:{device.id}", f"question:{question.id}"], False)


async def test_many_decisions_of_one_run_do_not_hide_another_threads_question(db):
    workspace_id, user, _other = await _team(db)
    busy, quiet = await _thread(db, workspace_id, user), await _thread(db, workspace_id, user)
    run = await _run(db, workspace_id, user, "running", ticket_key="PP-1")
    await _add(db, WorkflowRunSession(run_id=run.id, session_id=busy.id))
    db.add_all([_question(busy) for _ in range(MANY)])
    db.add_all([_approval(busy) for _ in range(MANY)])
    waiting = await _add(db, _question(quiet, created_at=utc_now() - OLD))
    ids, truncated = await _queue(db, user, workspace_id)
    assert len(ids) == 2 and ids[1] == f"question:{waiting.id}" and truncated is False


async def test_device_approvals_of_unreadable_threads_do_not_use_up_the_cap(db):
    workspace_id, user, other = await _team(db)
    (await db.get(Project, workspace_id)).access_mode = "limited"  # members do not read each other's threads
    foreign = await _job(db, workspace_id, user, await _thread(db, workspace_id, other))
    own = await _job(db, workspace_id, user, await _thread(db, workspace_id, user))
    db.add_all([_device_approval(foreign) for _ in range(MANY)])
    mine = await _add(db, _device_approval(own, created_at=utc_now() - OLD))
    assert await _queue(db, user, workspace_id) == ([f"device_approval:{mine.id}"], False)


async def test_reviews_a_person_may_not_approve_do_not_use_up_the_cap(db):
    workspace_id, user, _other = await _team(db)
    thread = await _thread(db, workspace_id, user)
    mine = await _add(db, _approval(thread, created_at=utc_now() - OLD))
    # Four eyes: the requester sees their own governance review and does not decide it.
    db.add_all([Approval(workspace_id=workspace_id, requested_by=user.id, status="pending", action="skill.publish")
                for _ in range(MANY)])
    assert await _queue(db, user, workspace_id) == ([f"approval:{mine.id}"], False)


async def test_an_imminent_expiry_survives_many_newer_approvals(db):
    workspace_id, user, _other = await _team(db)
    thread, now = await _thread(db, workspace_id, user), utc_now()
    job = await _job(db, workspace_id, user, thread)
    db.add_all([_approval(thread, created_at=now) for _ in range(MANY)])
    urgent = await _add(db, _device_approval(job, created_at=now - OLD, expires_at=now + timedelta(minutes=2)))
    ids, truncated = await _queue(db, user, workspace_id)
    assert ids[0] == f"device_approval:{urgent.id}" and truncated is True


async def test_the_scan_keeps_a_bounded_number_of_candidates(db, monkeypatch):
    workspace_id, user, _other = await _team(db)
    monkeypatch.setattr(personal, "MAX_SCAN", 10)
    thread, now = await _thread(db, workspace_id, user), utc_now()
    questions = [_question(thread, created_at=now - timedelta(minutes=age)) for age in range(MANY)]
    db.add_all(questions)
    await db.flush()
    sizes, best = [], personal._best

    def measured(entries):
        sizes.append(len(entries))
        return best(entries)

    monkeypatch.setattr(personal, "_best", measured)
    ids, truncated = await _queue(db, user, workspace_id)
    assert ids == [f"question:{row.id}" for row in questions[:10]] and truncated is True
    assert len(sizes) > MANY // 10 and max(sizes) <= 20


async def test_decision_pages_reach_every_authorized_question_once(db):
    workspace, user, other = await _team(db)
    thread = await _thread(db, workspace, user)
    foreign = await _thread(db, workspace, other)
    questions = [_question(thread, created_at=utc_now()) for _ in range(MANY)]
    db.add_all([*questions, _question(foreign, created_at=utc_now())])
    await db.flush()
    cursor, seen = "", []
    for _ in range(MANY // personal.MAX_ITEMS + 2):
        page = await personal.personal_queue(db, user, workspace, decision_after=cursor)
        seen.extend(card["id"] for card in page["items"])
        cursor = page["next"]
        if cursor is None:
            break
    assert cursor is None
    assert len(seen) == len(set(seen)) == MANY
    assert set(seen) == {f"question:{question.id}" for question in questions}
