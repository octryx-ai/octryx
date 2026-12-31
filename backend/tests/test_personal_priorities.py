"""A person's priorities in one Workspace: whose they are, what comes first and where each card leads."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import (
    Approval,
    ClarificationQuestion,
    Project,
    Session,
    User,
    WorkflowRun,
    WorkflowRunSession,
    WorkItem,
)
from app.models.runtime.work_item_claim import WorkItemClaim
from app.services.attention import personal
from app.services.attention.personal import personal_queue
from app.services.workflow_runs.records import new_chat_session, start_run
from app.time_utils import utc_now
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider, seed_workspace
from tests.phased_workflow_fixtures import publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]

FIELDS = {"id", "kind", "title", "reason", "href", "updated_at", "due_at", "step", "ticket"}
DEFINITION = {
    "execution_kind": "phased",
    "nodes": [{"id": "start", "type": "start"},
              {"id": "go", "type": "user_confirmation", "label": "Go on?", "config": {"subject": "advance"}},
              {"id": "done", "type": "outcome", "config": {"outcome": "done"}},
              {"id": "blocked", "type": "outcome", "config": {"outcome": "blocked"}}],
    "edges": [{"id": "e0", "source_node_id": "start", "target_node_id": "go"},
              {"id": "r0", "source_node_id": "go", "target_node_id": "done", "when": "confirmed"},
              {"id": "r1", "source_node_id": "go", "target_node_id": "blocked", "when": "changed"},
              {"id": "r2", "source_node_id": "go", "target_node_id": "blocked", "when": "stopped"}],
}


async def _person(db, workspace_id: str | None) -> User:
    user_id = (await seed_member(db, workspace_id=workspace_id, role="member") if workspace_id
               else await seed_outsider(db))
    return await db.get(User, user_id)


async def _team(db) -> tuple[str, User, User]:
    workspace_id = await seed_workspace(db)
    return workspace_id, await _person(db, workspace_id), await _person(db, workspace_id)


async def _add(db, row):
    db.add(row)
    await db.flush()
    return row


async def _item(db, workspace_id: str, assignee: str | None = None, *, due: str | None = None, **values) -> WorkItem:
    return await _add(db, WorkItem(**{
        "project_id": workspace_id, "source_type": "jira", "source_instance": "test", "title": "Checkout fails",
        "source_key": f"PP-{uuid.uuid4().hex[:8]}", "assignee": assignee,
        "source_fields_json": {"raw": {"fields": {"duedate": due}}} if due else {}, **values}))


async def _run(db, workspace_id: str, user: User, status: str, **values) -> WorkflowRun:
    return await _add(db, WorkflowRun(**{
        "project_id": workspace_id, "workflow_kind": "phased", "workflow_key": "delivery", "title": f"{status} run",
        "requested_by": user.id, "status": status, "current_node_id": "build", **values}))


async def _gate(db, workspace_id: str, requester: User, item: WorkItem | None = None, **options) -> WorkflowRun:
    return await start_run(db, user=requester, workflow_key=await publish_phased(db, DEFINITION),
                           project_id=workspace_id, work_item_id=item.id if item else None,
                           session=await new_chat_session(db, requester, workspace_id), **options)


async def _cards(db, user: User, workspace_id: str) -> list[dict]:
    await db.flush()
    queue = await personal_queue(db, user, workspace_id)
    assert set(queue) == {"items", "truncated"}
    assert all(set(card) == FIELDS and card["href"].startswith("/chat?") for card in queue["items"])
    return queue["items"]


async def _ids(db, user: User, workspace_id: str) -> list[str]:
    return [card["id"] for card in await _cards(db, user, workspace_id)]


async def test_decisions_come_first_and_every_card_opens_its_own_target(db):
    workspace_id, user, _other = await _team(db)
    today = utc_now().date()
    plain = await _item(db, workspace_id, user.username.upper())
    overdue = await _item(db, workspace_id, user.email, due=(today - timedelta(days=1)).isoformat())
    soon = await _item(db, workspace_id, user.username, due=today.isoformat())
    running = await _run(db, workspace_id, user, "running")
    paused = await _run(db, workspace_id, user, "paused", pause_reason="turn_failed")
    gate = await _gate(db, workspace_id, user)

    cards = await _cards(db, user, workspace_id)
    assert [(card["id"], card["kind"], card["reason"]) for card in cards] == [
        (f"run:{gate.id}", "decision", "decision"), (f"run:{paused.id}", "paused", "paused"),
        (f"task:{overdue.id}", "task", "overdue"), (f"task:{soon.id}", "task", "due_soon"),
        (f"run:{running.id}", "running", "running"), (f"task:{plain.id}", "task", "assigned")]
    by_id = {card["id"]: card for card in cards}
    link = await db.scalar(select(WorkflowRunSession.session_id).where(WorkflowRunSession.run_id == gate.id))
    assert by_id[f"run:{gate.id}"]["href"] == f"/chat?session_id={link}"
    assert by_id[f"run:{paused.id}"]["href"] == (
        f"/chat?area=work&work_view=runs&workspace_id={workspace_id}&runs_at={paused.id}")
    task = by_id[f"task:{overdue.id}"]
    assert task["href"] == f"/chat?area=work&workspace_id={workspace_id}&work_item_id={overdue.id}"
    assert (task["due_at"], task["ticket"]) == ((today - timedelta(days=1)).isoformat(), overdue.source_key)
    assert by_id[f"task:{plain.id}"]["due_at"] is None and by_id[f"run:{running.id}"]["step"] == "build"


async def test_a_run_replaces_its_task_and_a_decision_replaces_both(db):
    workspace_id, user, _other = await _team(db)
    item = await _item(db, workspace_id, user.username)
    gate = await _gate(db, workspace_id, user, item)
    running = await _run(db, workspace_id, user, "running", work_item_id=item.id)
    [card] = await _cards(db, user, workspace_id)
    assert (card["id"], card["ticket"]) == (f"run:{gate.id}", item.source_key)
    gate.status = "completed"
    assert await _ids(db, user, workspace_id) == [f"run:{running.id}"]
    running.status = "completed"
    assert await _ids(db, user, workspace_id) == [f"task:{item.id}"]


async def test_other_people_other_workspaces_and_finished_work_stay_out(db):
    workspace_id, user, other = await _team(db)
    elsewhere = await seed_workspace(db)
    await _item(db, workspace_id, other.username)
    await _item(db, workspace_id)
    await _item(db, workspace_id, user.username, work_state="done")
    await _item(db, workspace_id, user.username, work_state="completed")
    await _item(db, elsewhere, user.username)
    await _run(db, workspace_id, other, "running")
    await _run(db, workspace_id, other, "paused")
    await _run(db, workspace_id, user, "completed")
    await _run(db, elsewhere, user, "running")
    await _gate(db, workspace_id, other)
    assert await _ids(db, user, workspace_id) == []


async def test_outsiders_and_deactivated_accounts_get_nothing(db):
    workspace_id, user, _other = await _team(db)
    outsider = await _person(db, None)
    await _item(db, workspace_id, user.username)
    await _item(db, workspace_id, outsider.username)
    assert len(await _ids(db, user, workspace_id)) == 1
    assert await _ids(db, outsider, workspace_id) == []
    user.is_active = False
    assert await _ids(db, user, workspace_id) == []


async def test_the_responsible_person_decides_without_a_link_into_a_private_thread(db):
    workspace_id, requester, reporter = await _team(db)
    (await db.get(Project, workspace_id)).access_mode = "limited"  # members do not read each other's threads
    item = await _item(db, workspace_id, reporter=reporter.username)
    run = await _gate(db, workspace_id, requester, item, automatic=True)
    assert run.responsible_user_id == reporter.id
    [card] = await _cards(db, reporter, workspace_id)
    assert (card["id"], card["kind"]) == (f"run:{run.id}", "decision")
    assert card["href"] == f"/chat?area=work&work_view=runs&workspace_id={workspace_id}&runs_at={run.id}"


async def test_an_active_claim_makes_a_person_responsible_until_it_ends(db):
    workspace_id, user, other = await _team(db)
    item = await _item(db, workspace_id, other.username)
    claim = await _add(db, WorkItemClaim(
        id=str(uuid.uuid4()), project_id=workspace_id, work_item_id=item.id, holder_kind="user",
        holder_ref_hash="a" * 24, holder_user_id=user.id, epoch=1, lease_seconds=600,
        lease_until=utc_now() + timedelta(minutes=10)))
    [card] = await _cards(db, user, workspace_id)
    assert (card["id"], card["reason"]) == (f"task:{item.id}", "responsible")
    claim.lease_until = utc_now() - timedelta(minutes=1)
    assert await _ids(db, user, workspace_id) == []


async def test_session_decisions_are_the_owners_and_name_their_run_once(db):
    workspace_id, user, other = await _team(db)
    thread = await _add(db, Session(user_id=user.id, project_id=workspace_id))
    run = await _run(db, workspace_id, user, "running", ticket_key="PP-1")
    await _add(db, WorkflowRunSession(run_id=run.id, session_id=thread.id))
    expires = utc_now() + timedelta(hours=1)

    def question(**values) -> ClarificationQuestion:
        return ClarificationQuestion(**{"session_id": thread.id, "project_id": workspace_id, "status": "open",
                                        "question_id": uuid.uuid4().hex, "question_text": "Which branch?",
                                        "requested_by": user.id, "expires_at": expires, **values})

    asked = await _add(db, question())
    await _add(db, question(expires_at=utc_now() - timedelta(hours=1)))
    [card] = await _cards(db, user, workspace_id)
    assert (card["id"], card["href"], card["ticket"]) == (
        f"question:{asked.id}", f"/chat?session_id={thread.id}", "PP-1")
    assert card["due_at"].startswith(expires.isoformat())
    assert await _ids(db, other, workspace_id) == []


async def test_approvals_stay_with_the_threads_owner_and_follow_four_eyes(db):
    workspace_id, user, other = await _team(db)
    thread = await _add(db, Session(user_id=user.id, project_id=workspace_id))
    pending = await _add(db, Approval(session_id=thread.id, requested_by=user.id, status="pending",
                                      action="jira.write"))
    # The requester's own governance review and a run's approval row are not theirs to give.
    await _add(db, Approval(workspace_id=workspace_id, requested_by=other.id, status="pending", action="skill.publish"))
    await _add(db, Approval(workspace_id=workspace_id, requested_by=other.id, status="pending",
                            action="workflow_run.approval: Delivery"))
    [card] = await _cards(db, user, workspace_id)
    assert (card["id"], card["href"]) == (f"approval:{pending.id}", f"/chat?session_id={thread.id}")
    assert await _ids(db, other, workspace_id) == []


async def test_only_a_valid_stored_due_date_is_a_deadline(db):
    workspace_id, user, _other = await _team(db)
    await _item(db, workspace_id, user.username, due="soon")
    await _item(db, workspace_id, user.username, sprint_json={"name": "Sprint 1", "endDate": "2020-01-01"})
    far = (utc_now().date() + timedelta(days=30)).isoformat()
    await _item(db, workspace_id, user.username, due=far)
    cards = await _cards(db, user, workspace_id)
    assert {card["reason"] for card in cards} == {"assigned"}
    assert [card["due_at"] for card in cards] == [far, None, None]


async def test_a_cut_list_says_so(db, monkeypatch):
    workspace_id, user, _other = await _team(db)
    for _ in range(3):
        await _item(db, workspace_id, user.username)
    assert (await personal_queue(db, user, workspace_id))["truncated"] is False
    monkeypatch.setattr(personal, "MAX_ITEMS", 2)
    cut = await personal_queue(db, user, workspace_id)
    assert cut["truncated"] is True and len(cut["items"]) == 2
    monkeypatch.setattr(personal, "MAX_ITEMS", 50)
    monkeypatch.setattr(personal, "MAX_SCAN", 2)
    assert (await personal_queue(db, user, workspace_id))["truncated"] is True


async def test_old_deadline_survives_recent_task_limit(db, monkeypatch):
    workspace, user, other = await _team(db)
    monkeypatch.setattr(personal, "MAX_SCAN", 2)
    yesterday = (utc_now().date() - timedelta(days=1)).isoformat()
    urgent = await _item(db, workspace, user.username, due=yesterday)
    await _item(db, workspace, user.username, due="2025-02-30")
    await _item(db, workspace, user.username)
    await _item(db, workspace, other.username, due="2001-01-01")
    queue = await personal_queue(db, user, workspace)
    assert queue["truncated"] and len(queue["items"]) == 2
    assert queue["items"][0]["id"] == f"task:{urgent.id}"
    assert queue["items"][0]["reason"] == "overdue"


async def test_deadlines_across_default_batches_keep_recency_and_id_order(db):
    workspace, user, _ = await _team(db)
    now = utc_now()
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    same_time = now - timedelta(days=2)
    oldest = await _item(db, workspace, user.username, due=yesterday, updated_at=same_time)
    tied = await _item(db, workspace, user.username, due=yesterday, updated_at=same_time)
    for _ in range(101):
        await _item(db, workspace, user.username, updated_at=now)
    recent = await _item(db, workspace, user.username, due=yesterday, updated_at=now)
    expected = [recent.id, *sorted([oldest.id, tied.id])]
    queue = await personal_queue(db, user, workspace)
    assert queue["truncated"] and len(queue["items"]) == personal.MAX_ITEMS
    ids = [card["id"] for card in queue["items"]]
    assert ids[:3] == [f"task:{key}" for key in expected]
    assert ids == await _ids(db, user, workspace)


async def test_timed_deadline_precedes_same_day_date_for_all_sources(db):
    workspace, user, _ = await _team(db)
    day = (utc_now().date() + timedelta(days=1)).isoformat()
    timed = await _item(db, workspace, user.username, source_type="external",
                        source_fields_json={"due_at": day + "T14:00:00+02:00"})
    untimed = await _item(db, workspace, user.username, due=day)
    first, second = await _cards(db, user, workspace)
    assert first["id"] == f"task:{timed.id}" and first["due_at"] == day + "T12:00:00+00:00"
    assert second["id"] == f"task:{untimed.id}" and second["due_at"] == day


async def test_a_question_with_an_expiry_wins_over_a_run_decision_without_one(db):
    workspace, user, _ = await _team(db)
    thread = await _add(db, Session(user_id=user.id, project_id=workspace))
    run = await _run(db, workspace, user, "waiting", waiting_kind=personal.WAITING_REPLY)
    await _add(db, WorkflowRunSession(run_id=run.id, session_id=thread.id))
    question = await _add(db, ClarificationQuestion(
        session_id=thread.id, project_id=workspace, status="open", question_id=uuid.uuid4().hex,
        question_text="Which change?", requested_by=user.id, expires_at=utc_now() + timedelta(hours=1)))
    assert await _ids(db, user, workspace) == [f"question:{question.id}"]


async def test_run_preserves_the_urgency_of_the_underlying_task(db):
    workspace, user, _ = await _team(db)
    overdue = await _item(db, workspace, user.username, due="2001-01-01")
    run = await _run(db, workspace, user, "running", work_item_id=overdue.id)
    [card] = await _cards(db, user, workspace)
    assert card["id"] == f"run:{run.id}" and card["reason"] == "overdue"
