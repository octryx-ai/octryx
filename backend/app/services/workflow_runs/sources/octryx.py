"""The platform's own state as a flow source, for the run's Workspace only and read as the run's requester sees it in
Work: runs that finished, failed or wait, changed Work items, open Epics, failed PR builds, stalled pool entries."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project, User, WorkflowRun
from ....models.runtime.secure_work import WorkItem, WorkPullRequest
from ....time_utils import utc_now
from ...data_access.viewer import as_viewer
from .contract import SourceContractError, SourceRequest, minutes_ago

KINDS = ("run", "work_item", "epic", "check", "handover")
DEFAULT_WINDOW_MINUTES = 24 * 60
MAX_EPICS = 20
MAX_SCAN = 500  # rows a kind reads before the status/assignee filters, which work on what the item shows
STALLED_MINUTES = 60
_RUN_STATUSES = ("completed", "stopped", "failed", "paused", "waiting")


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment is not None else None


def _kinds(query: dict[str, Any]) -> list[str]:
    from .jira import query_kinds

    asked = query_kinds(query) or list(KINDS)
    if unknown := sorted(set(asked) - set(KINDS)):
        raise SourceContractError("source_query_invalid", f"The octryx source has no kind {', '.join(unknown)}; "
                                                          f"it lists {', '.join(KINDS)}.")
    return asked


def _run_state(run: WorkflowRun) -> str:
    if run.status == "completed":
        return f"completed: {run.outcome}" if run.outcome else "completed"
    return f"paused: {run.pause_reason}" if run.status == "paused" and run.pause_reason else str(run.status)


async def _runs(db: AsyncSession, request: SourceRequest, since: datetime, viewer: User) -> list[dict[str, Any]]:
    from ...project.private_workspace import outside_foreign_private

    own = request.run
    rows = (await db.execute(_titled(select(WorkflowRun).where(
        WorkflowRun.project_id == request.workspace_id, outside_foreign_private(WorkflowRun.project_id, viewer.id),
        WorkflowRun.updated_at >= since, WorkflowRun.status.in_(_RUN_STATUSES),
        *((WorkflowRun.id != own.id, WorkflowRun.workflow_key != own.workflow_key) if own is not None else ()),
    ), WorkflowRun.title, request).order_by(WorkflowRun.updated_at.desc()).limit(MAX_SCAN))).scalars().all()
    people = await _names(db, {run.responsible_user_id for run in rows if run.responsible_user_id})
    return [{"id": run.id, "title": run.title or run.workflow_key, "kind": "run", "status": _run_state(run),
             "assignee": people.get(run.responsible_user_id or ""), "created_at": _iso(run.created_at),
             "updated_at": _iso(run.updated_at), "link": f"/chat?area=work&work_view=runs&run_id={run.id}",
             "raw": {"workflow_key": run.workflow_key, "ticket": run.ticket_key, "error": (run.last_error or "")[:500]
                     or None}} for run in rows]


async def _names(db: AsyncSession, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.display_name, User.username).where(User.id.in_(ids)))).all()
    return {row.id: row.display_name or row.username for row in rows}


def _titled(statement: Any, column: Any, request: SourceRequest) -> Any:
    text = request.query.get("text")
    return statement.where(column.icontains(str(text), autoescape=True)) if text not in (None, "") else statement


def _desk_projects(project: Project | None) -> set[str]:
    # The Jira projects this Workspace connected as its service desk (the jsm source).
    from .binding import bindings

    desk = bindings(project).get("jsm") or {}
    return {str(desk["project_key"])} if desk.get("project_key") else set()


def _customer_written(item: WorkItem, desk_projects: set[str]) -> bool:
    # Imported from anything but the platform or the team's own Jira: a service desk, ServiceNow or another system.
    if item.source_type == "platform":
        return False
    if item.source_type == "jira":
        return str(item.source_project_key or "").upper() in desk_projects
    return True


def _work_item(item: WorkItem, kind: str, status: str, raw: dict[str, Any], desk: set[str]) -> dict[str, Any]:
    return {"id": item.source_key or item.id, "title": item.title or item.source_key or item.id, "kind": kind,
            "status": status, "assignee": item.assignee, "created_at": _iso(item.created_at),
            "updated_at": _iso(item.updated_at), "link": item.source_url or f"/chat?area=work&work_item_id={item.id}",
            "external": _customer_written(item, desk), "raw": raw}


async def _work_items(db: AsyncSession, request: SourceRequest, since: datetime, _viewer: User
                      ) -> list[dict[str, Any]]:
    desk = _desk_projects(await db.get(Project, request.workspace_id))
    rows = (await db.execute(_titled(select(WorkItem).where(
        WorkItem.project_id == request.workspace_id, WorkItem.updated_at >= since,
    ), WorkItem.title, request).order_by(WorkItem.updated_at.desc()).limit(MAX_SCAN))).scalars().all()
    return [_work_item(item, "work_item", item.work_state, {"issue_type": item.issue_type,
                                                            "source_status": item.source_status}, desk)
            for item in rows]


async def _epics(db: AsyncSession, request: SourceRequest, _since: datetime, _viewer: User) -> list[dict[str, Any]]:
    from ...secure_work.epic_progress.service import epic_progress
    from ...secure_work.external_activity_values import TERMINAL_WORK_STATES

    # Progress is a state, not an event: every open Epic shows, however long since it last changed.
    desk = _desk_projects(await db.get(Project, request.workspace_id))
    rows = (await db.execute(_titled(select(WorkItem).where(
        WorkItem.project_id == request.workspace_id, WorkItem.issue_type.ilike("epic"),
        WorkItem.work_state.notin_(sorted(TERMINAL_WORK_STATES)),
    ), WorkItem.title, request).order_by(WorkItem.updated_at.desc()).limit(MAX_EPICS))).scalars().all()
    items = []
    for epic in rows:
        summary = dict((await epic_progress(db, epic)).get("summary") or {})
        status = f"{summary.get('done', 0)} of {summary.get('total', 0)} stories done"
        items.append(_work_item(epic, "epic", status, summary, desk))
    return items


async def _checks(db: AsyncSession, request: SourceRequest, since: datetime, _viewer: User) -> list[dict[str, Any]]:
    rows = (await db.execute(_titled(select(WorkPullRequest, WorkItem).join(
        WorkItem, WorkItem.id == WorkPullRequest.work_item_id).where(
        WorkItem.project_id == request.workspace_id, WorkPullRequest.build_status == "failed",
        or_(WorkPullRequest.source_updated_at >= since, WorkPullRequest.last_synced_at >= since),
    ), WorkPullRequest.title, request).order_by(WorkPullRequest.last_synced_at.desc()).limit(MAX_SCAN))).all()
    return [{"id": pr.pr_key or f"{pr.repository_slug}#{pr.pr_id}", "title": pr.title or pr.pr_url, "kind": "check",
             "status": "build failed", "assignee": item.assignee, "created_at": _iso(pr.source_created_at),
             "updated_at": _iso(pr.source_updated_at or pr.last_synced_at), "link": pr.pr_url,
             "raw": {"repository": pr.repository_slug, "work_item": item.source_key}} for pr, item in rows]


async def _handovers(db: AsyncSession, request: SourceRequest, _since: datetime, viewer: User
                     ) -> list[dict[str, Any]]:
    from ...session.handover_pool import pool_entries

    # Waiting work is a state too; an entry nobody took for an hour is stalled. Only entries offered to the viewer.
    stalled_before = utc_now() - timedelta(minutes=STALLED_MINUTES)
    items = []
    for entry in await pool_entries(db, viewer, workspace_id=request.workspace_id):
        created = datetime.fromisoformat(entry["created_at"]) if entry.get("created_at") else None
        stalled = created is not None and created <= stalled_before
        items.append({"id": entry["id"], "title": entry["title"], "kind": "handover",
                      "status": "stalled" if stalled else "waiting", "created_at": entry.get("created_at"),
                      "link": f"/chat?session_id={entry['session_id']}",
                      "raw": {"state": entry.get("state"), "summary": (entry.get("summary") or "")[:500] or None}})
    return items


_READERS = {"run": _runs, "work_item": _work_items, "epic": _epics, "check": _checks, "handover": _handovers}


def _matches(item: dict[str, Any], query: dict[str, Any]) -> bool:
    for field in ("status", "assignee"):
        if query.get(field) not in (None, "") and str(query[field]).lower() not in str(item.get(field) or "").lower():
            return False
    return query.get("text") in (None, "") or str(query["text"]).lower() in str(item.get("title") or "").lower()


async def octryx_items(db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
    query = request.query
    if (request.run is None and request.requester is None) or not request.workspace_id:
        raise SourceContractError("source_needs_run", "The octryx source is read by a run or a person, in a Workspace.")
    if query.get("cursor") not in (None, "") or query.get("until") not in (None, ""):
        raise SourceContractError("source_query_invalid", "The octryx source answers one page, up to now.")
    minutes = minutes_ago(query.get("since"))
    since = utc_now() - timedelta(minutes=DEFAULT_WINDOW_MINUTES if minutes is None else minutes)
    kinds, viewer = _kinds(query), await _viewer(db, request)
    found: dict[str, list[dict[str, Any]]] = {}
    with as_viewer(viewer.id):
        for kind in kinds:
            found[kind] = [item for item in await _READERS[kind](db, request, since, viewer) if _matches(item, query)]
    return {"items": _shared(found, query["limit"])}


def _shared(found: dict[str, list[dict[str, Any]]], limit: int) -> list[dict[str, Any]]:
    # Every asked kind gets its share of the limit first; what a kind leaves unused goes to the others in order.
    share = max(1, limit // max(1, len(found)))
    items = [item for rows in found.values() for item in rows[:share]]
    rest = [item for rows in found.values() for item in rows[share:]]
    return (items + rest)[:limit]


async def _viewer(db: AsyncSession, request: SourceRequest) -> User:
    # The run's requester (a scheduled run's is the flow's author) sees here what Work shows them, nothing more.
    from ...project.private_workspace import refuse_foreign_private
    from ...secure_work.access import work_scope_project_ids

    viewer_id = request.run.requested_by if request.run is not None else request.requester.id
    viewer = await db.get(User, viewer_id) if viewer_id else None
    scope = await work_scope_project_ids(db, viewer) if viewer is not None else set()
    if viewer is None or (scope is not None and request.workspace_id not in scope) or await refuse_foreign_private(
            db, request.workspace_id, viewer.id):
        raise SourceContractError("source_not_allowed", "The run's requester does not see this Workspace's work.")
    return viewer


__all__ = ["KINDS", "octryx_items"]
