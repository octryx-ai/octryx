"""One person's priorities in one Workspace: their decisions, interrupted and running runs, and open work.
The caller authorizes the Workspace and refuses API keys; Work scope and session access are still checked here."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval, ClarificationQuestion, DeviceJob, DeviceJobApproval, Session, User
from ...models.project.task import Task, TaskRun
from ...models.runtime.secure_work import WorkItem
from ...models.runtime.workflow_run import WorkflowRun, WorkflowRunSession
from ...time_utils import utc_now
from ...work_item_values import TERMINAL_STATES, TERMINAL_WORK_STATES, normalize_deadline, stored_deadline, urgency
from ..approval.access import approval_visibility_clause, is_governance_review
from ..approval.decidable import may_decide
from ..approval.detail import latest_preview_payload
from ..change_preview.presentation import approval_texts
from ..governance.four_eyes import decide_four_eyes
from ..work_item_scope import work_scope_project_ids
from ..workflow_runs.access import run_access
from ..workflow_runs.hitl_actions import APPROVAL_ACTION_PREFIX
from ..workflow_runs.states import (
    ACTIVE_STATUSES,
    STATUS_PAUSED,
    STATUS_WAITING,
    WAITING_APPROVAL,
    WAITING_AUDIENCE_RECEIPT,
    WAITING_CONFIRMATION,
    WAITING_FUNCTIONAL_ACCEPTANCE,
    WAITING_REPLY,
    WAITING_TOOL_APPROVAL,
)
from ..workspace_access.private_workspace import refuse_foreign_private
from .personal_cards import card as new_card
from .personal_cards import decision_key, deduplicated, iso, priority
from .personal_runs import current_node, decides_run, opens_session, run_href, run_step
from .responsibility import active_claim, assigned_to

MAX_ITEMS = 50
MAX_SCAN = 100  # candidates retained per source
DUE_SOON = timedelta(days=3)
_CLOSED = sorted(TERMINAL_STATES | TERMINAL_WORK_STATES)
_DECISION_WAITS = (WAITING_REPLY, WAITING_CONFIRMATION, WAITING_APPROVAL, WAITING_TOOL_APPROVAL,
                   WAITING_FUNCTIONAL_ACCEPTANCE, WAITING_AUDIENCE_RECEIPT)


def _due(item: WorkItem | None) -> str | None:
    return stored_deadline(item.source_fields_json) if item is not None else None


async def _pages(db: AsyncSession, query: Any, key: Any) -> AsyncIterator[list[Any]]:
    # Every row of the query, one bounded page at a time. ``key`` is the primary key of the query's first entity: a row
    # updated between two pages is neither skipped nor repeated.
    last = None
    while True:
        page = query if last is None else query.where(key > last)
        rows = list((await db.execute(page.order_by(key).limit(MAX_SCAN))).all())
        if not rows:
            return
        last, full = rows[-1][0].id, len(rows) == MAX_SCAN
        yield rows
        if not full:
            return


def _retain(entries: list[tuple], after: str | None) -> tuple[list[tuple], bool]:
    if after is None:
        return _best(entries)
    # The detail list exposes individual questions even when a single run groups several of them.
    page = [entry for entry in entries if entry[0]["kind"] == "decision" and decision_key(entry[0]) > after]
    page.sort(key=lambda entry: decision_key(entry[0]))
    return page[:MAX_ITEMS], len(page) > MAX_ITEMS


def _best(entries: list[tuple]) -> tuple[list[tuple], bool]:
    # The first MAX_SCAN of (card, run id, Work item id, ...) in the order of the queue. Cards that ``deduplicated``
    # would drop go first, so many cards of one run or item never push out another decision.
    ranked = sorted(entries, key=lambda entry: entry[0]["id"])
    ranked.sort(key=lambda entry: entry[0]["updated_at"] or "", reverse=True)
    ranked.sort(key=lambda entry: priority(entry[0]))
    runs: set[str] = set()
    items: set[str] = set()
    kept = []
    for entry in ranked:
        card, run_id, item_id = entry[:3]
        if run_id in runs or (card["kind"] != "decision" and item_id in items):
            continue
        runs.update({run_id} - {None})
        items.update({item_id} - {None})
        kept.append(entry)
    return kept[:MAX_SCAN], len(kept) > MAX_SCAN


async def _run_cards(db: AsyncSession, user: User, workspace_id: str,
                     after: str | None = None) -> tuple[list[tuple], bool]:
    mine = or_(WorkflowRun.requested_by == user.id, WorkflowRun.responsible_user_id == user.id)
    # Another person's run shows only while its current decision is this person's to give.
    query = select(WorkflowRun, WorkItem).outerjoin(
        WorkItem, (WorkItem.id == WorkflowRun.work_item_id) & (WorkItem.project_id == workspace_id),
    ).where(WorkflowRun.project_id == workspace_id, or_(
        WorkflowRun.status.in_(sorted(ACTIVE_STATUSES)) & mine,
        (WorkflowRun.status == STATUS_WAITING) & WorkflowRun.waiting_kind.in_(_DECISION_WAITS)))
    kept: list[tuple] = []
    more = False
    now = utc_now().replace(tzinfo=UTC)
    async for page in _pages(db, query, WorkflowRun.id):
        found = []
        for run, item in page:
            access = await run_access(db, run, user)
            if access == "none":
                continue
            node = await current_node(db, run)
            decides = await decides_run(db, run, node, user, access)
            if not decides and user.id not in (run.requested_by, run.responsible_user_id):
                continue
            kind = "decision" if decides else "paused" if run.status == STATUS_PAUSED else "running"
            due = _due(item)
            reason = urgency(due, now, DUE_SOON) if kind == "running" else None
            found.append((new_card(
                f"run:{run.id}", kind, run.title or run.workflow_key, updated=run.updated_at,
                due=due, reason=reason,
                href="", step=run_step(run, node, decides=decides),
                ticket=item.source_key if item is not None else run.ticket_key), run.id, run.work_item_id, run))
        kept, cut = _retain(kept + found, after)
        more = more or cut
    # The address costs queries of its own, so only the kept cards get one.
    return [({**card, "href": await run_href(db, run, user, decides=card["kind"] == "decision")}, run_id, item_id)
            for card, run_id, item_id, run in kept], more


async def _with_runs(db: AsyncSession, workspace_id: str, found: list[tuple]) -> list[tuple]:
    # (card, session id, ...) becomes (card, run id, Work item id, ...) of the active run the session follows.
    runs = {session_id: (run_id, item_id, ticket) for session_id, run_id, item_id, ticket in (await db.execute(
        select(WorkflowRunSession.session_id, WorkflowRun.id, WorkflowRun.work_item_id, WorkflowRun.ticket_key)
        .join(WorkflowRun, WorkflowRun.id == WorkflowRunSession.run_id)
        .where(WorkflowRunSession.session_id.in_({entry[1] for entry in found if entry[1]}),
               WorkflowRunSession.active.is_(True), WorkflowRun.project_id == workspace_id,
               WorkflowRun.status.in_(sorted(ACTIVE_STATUSES)))
        .order_by(WorkflowRunSession.linked_at))).all()}
    entries = []
    for card, session_id, *rest in found:
        run_id, item_id, ticket = runs.get(session_id, (None, None, None))
        entries.append(({**card, "ticket": ticket}, run_id, item_id, *rest))
    return entries


async def _approval_cards(db: AsyncSession, user: User, workspace_id: str,
                          after: str | None = None) -> tuple[list[tuple], bool]:
    # A teammate may decide in a team thread, but it is on the owner's list only (as in the Inbox).
    sessions = select(Session.id).where(Session.project_id == workspace_id, Session.user_id == user.id)
    task_runs = select(TaskRun.id).join(Task, Task.id == TaskRun.task_id).where(Task.project_id == workspace_id)
    query = select(Approval).where(
        Approval.status == "pending",
        or_(Approval.session_id.in_(sessions), Approval.session_id.is_(None) & or_(
            Approval.workspace_id == workspace_id, Approval.task_run_id.in_(task_runs))),
        # A run's approval is decided on the run, under the run's own rule.
        ~Approval.action.startswith(APPROVAL_ACTION_PREFIX, autoescape=True))
    visible = await approval_visibility_clause(db, user.id)
    if visible is not None:
        query = query.where(visible)
    kept: list[tuple] = []
    more = False
    async for page in _pages(db, query, Approval.id):
        found = []
        for (approval,) in page:
            if not await may_decide(db, approval, user.id) or (is_governance_review(approval) and not (
                    await decide_four_eyes(db, approval.requested_by, user.id)).approved):
                continue
            href = (f"/chat?session_id={approval.session_id}" if approval.session_id
                    else f"/chat?area=operations&tab=approvalDetail&approval={approval.id}")
            found.append((new_card(f"approval:{approval.id}", "decision", None, href=href, updated=approval.created_at),
                          approval.session_id, approval))
        kept, cut = _retain(kept + await _with_runs(db, workspace_id, found), after)
        more = more or cut
    cards = []
    for card, run_id, item_id, approval in kept:  # the title reads the stored preview: only for the kept cards
        texts = approval_texts(await latest_preview_payload(db, approval.id), approval.action or "")
        cards.append(({**card, "title": str(texts["title"] or "Untitled")[:220]}, run_id, item_id))
    return cards, more


async def _session_decisions(db: AsyncSession, user: User, workspace_id: str,
                             after: str | None = None) -> tuple[list[tuple], bool]:
    now = utc_now()
    questions = select(ClarificationQuestion).join(Session, Session.id == ClarificationQuestion.session_id).where(
        ClarificationQuestion.status == "open", Session.user_id == user.id, Session.project_id == workspace_id,
        or_(ClarificationQuestion.expires_at.is_(None), ClarificationQuestion.expires_at > now))
    devices = select(DeviceJobApproval, DeviceJob).join(DeviceJob, DeviceJob.id == DeviceJobApproval.job_id).where(
        DeviceJobApproval.status == "pending", DeviceJobApproval.owner_user_id == user.id,
        DeviceJob.workspace_id == workspace_id, DeviceJobApproval.expires_at > now)
    kept, more = await _approval_cards(db, user, workspace_id, after)
    async for page in _pages(db, questions, ClarificationQuestion.id):
        found = [(new_card(f"question:{row.id}", "decision", row.question_text, updated=row.created_at,
                           due=iso(row.expires_at), href=f"/chat?session_id={row.session_id}"), row.session_id)
                 for (row,) in page]
        kept, cut = _retain(kept + await _with_runs(db, workspace_id, found), after)
        more = more or cut
    async for page in _pages(db, devices, DeviceJobApproval.id):
        found = [(new_card(f"device_approval:{row.id}", "decision", f"{row.tool} on your device",
                           updated=row.created_at, due=iso(row.expires_at),
                           href=f"/chat?session_id={job.session_id}"), job.session_id)
                 for row, job in page if await opens_session(db, job.session_id, user)]
        kept, cut = _retain(kept + await _with_runs(db, workspace_id, found), after)
        more = more or cut
    return kept, more


async def _task_cards(db: AsyncSession, user: User, workspace_id: str) -> tuple[list[tuple], bool]:
    assigned = await assigned_to(db, user, preference_workspace=workspace_id)
    # Project only the fields needed for ranking and display. The source payload may contain entire threads.
    query = select(
        WorkItem.id, assigned.label("assigned"), WorkItem.title, WorkItem.updated_at, WorkItem.source_status,
        WorkItem.work_state, WorkItem.source_key,
        func.coalesce(WorkItem.source_fields_json["due_at"].as_string(),
                      WorkItem.source_fields_json[("raw", "fields", "duedate")].as_string()).label("deadline"),
    ).where(
        WorkItem.project_id == workspace_id, WorkItem.work_state.not_in(_CLOSED),
        or_(assigned, active_claim(user.id)),
    ).order_by(WorkItem.updated_at.desc(), WorkItem.id)
    now = utc_now().replace(tzinfo=UTC)
    cards: list[tuple] = []
    more = False
    rows = await db.stream(query.execution_options(yield_per=MAX_SCAN))
    try:
        async for batch in rows.partitions(MAX_SCAN):
            for item in batch:
                # Only explicit dates and instants are deadlines; the end of a sprint is never inferred.
                due = normalize_deadline(item.deadline)
                reason = "assigned" if item.assigned else "responsible"
                reason = urgency(due, now, DUE_SOON) or reason
                cards.append((new_card(
                    f"task:{item.id}", "task", item.title, reason=reason, updated=item.updated_at,
                    due=due,
                    href=f"/chat?area=work&workspace_id={workspace_id}&work_item_id={item.id}",
                    step=item.source_status or item.work_state, ticket=item.source_key), None, item.id))
            # Stable sorting keeps the query's recency and ID tie-break across batches.
            cards.sort(key=lambda entry: priority(entry[0]))
            if len(cards) > MAX_SCAN:
                more = True
                del cards[MAX_SCAN:]
    finally:
        await rows.close()
    return cards, more


async def personal_queue(db: AsyncSession, user: User, workspace_id: str, *,
                         decision_after: str | None = None) -> dict[str, Any]:
    scope = await work_scope_project_ids(db, user)  # empty for a deactivated account
    if (scope is not None and workspace_id not in scope) or await refuse_foreign_private(db, workspace_id, user.id):
        return {"items": [], "truncated": False}
    entries: list[tuple] = []
    truncated = False
    if decision_after is not None:
        for source in (_run_cards, _session_decisions):
            found, more = await source(db, user, workspace_id, decision_after)
            entries += found
            truncated = truncated or more
        page, more = _retain(entries, decision_after)
        cards = [entry[0] for entry in page]
        return {"items": cards, "truncated": truncated or more,
                "next": decision_key(cards[-1]) if cards and (truncated or more) else None}
    for source in (_run_cards, _session_decisions, _task_cards):
        found, more = await source(db, user, workspace_id)
        entries += found
        truncated = truncated or more
    cards = deduplicated(entries)
    cards.sort(key=lambda card: card["updated_at"] or "", reverse=True)
    cards.sort(key=priority)
    return {"items": cards[:MAX_ITEMS], "truncated": truncated or len(cards) > MAX_ITEMS}


__all__ = ["MAX_ITEMS", "personal_queue"]
