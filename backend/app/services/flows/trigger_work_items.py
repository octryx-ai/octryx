"""Work item events from the row's own change in its flush: every writer (each intake, connector activity, a run) emits
work_item.created / status_changed / assigned / updated, so every synced system triggers flows with no own code."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from ...models import Project, WorkItem
from ...time_utils import utc_now
from .trigger_catalog import EventType, register_event_type
from .trigger_outbox import register_row_events

CREATED, STATUS_CHANGED, ASSIGNED, UPDATED = (
    "work_item.created", "work_item.status_changed", "work_item.assigned", "work_item.updated")
# Octryx's lane of any item (a synced one's too): not offered to a flow's When, read by the team trend facts.
LANE_CHANGED = "work_item.lane_changed"
# What someone reading the item would call a change; Octryx's own bookkeeping (sync state, task list) is not one.
# A bare source timestamp is no change: a system bumps it for any touch, the flow's own comment included.
CONTENT_FIELDS = ("title", "description", "priority", "issue_type")


def _changed(row: WorkItem, name: str) -> tuple[Any, Any] | None:
    history = inspect(row).attrs[name].history
    if not history.has_changes():
        return None
    before = history.deleted[0] if history.deleted else None
    after = history.added[0] if history.added else None
    return None if before == after else (before, after)


def _status_field(row: WorkItem) -> str:
    # A synced item's status is its system's; a platform item has only Octryx's lane.
    return "work_state" if row.source_type == "platform" else "source_status"


def desk_projects(project: Any) -> set[str]:
    from ..workflow_runs.sources.binding import bindings

    desk = bindings(project).get("jsm") or {} if project is not None else {}
    return {str(desk["project_key"]).upper()} if desk.get("project_key") else set()


def _desk_projects(session: Session, workspace_id: str) -> set[str]:
    # Past the data viewer, on the flush's own connection: a flush may come before a request has its viewer.
    config = session.connection().execute(select(Project.config).where(Project.id == workspace_id)).scalar()
    return desk_projects(SimpleNamespace(config=config))


def item_source(row: WorkItem, desk: set[str]) -> tuple[str, bool]:
    # (source key, from outside the company): a service desk, ServiceNow or another system is the customer's.
    if row.source_type == "platform":
        return "octryx", False
    if row.source_type == "jira":
        from_desk = str(row.source_project_key or "").upper() in desk
        return ("jsm" if from_desk else "jira"), from_desk
    return str(row.source_type or ""), True


def is_external(row: Any, project: Any) -> bool:
    # Whether the item's own content (title, error, comments) came from outside the company.
    return row is not None and item_source(row, desk_projects(project))[1]


def item_organization(row: WorkItem) -> dict[str, Any] | None:
    # Jira keeps the mapped Organizations field at the top; an intake source keeps its fields under its own type.
    stored = row.source_fields_json if isinstance(row.source_fields_json, dict) else {}
    nested = stored.get(row.source_type) if isinstance(stored.get(row.source_type), dict) else {}
    found = stored.get("organization") or nested.get("organization")
    return found if isinstance(found, dict) else None


def _data(row: WorkItem, external: bool, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    stamp = row.last_source_updated_at or row.updated_at
    created = row.source_created_at or row.created_at or utc_now()
    return {"id": row.source_key or row.id, "work_item_id": row.id, "title": row.title, "kind": row.issue_type,
            "status": getattr(row, _status_field(row)), "lane": row.work_state or "intake", "assignee": row.assignee,
            "customer": row.reporter if external else None,
            "organization": item_organization(row) if external else None, "link": row.source_url or
            f"/chat?area=work&work_item_id={row.id}", "created_at": created.isoformat(),
            "updated_at": stamp.isoformat() if stamp else None,
            **({"previous": previous} if previous else {})}


def _first_sync(session: Session, row: WorkItem) -> bool:
    # An item imported before its sync config ever completed a run was there before anyone could bind a flow to it,
    # however many first attempts failed or were blocked.
    from sqlalchemy import func

    from ...models import WorkItemSyncRun

    if not row.sync_config_id:
        return False
    completed = session.connection().execute(select(func.count()).select_from(WorkItemSyncRun).where(
        WorkItemSyncRun.sync_config_id == row.sync_config_id, WorkItemSyncRun.status == "completed")).scalar()
    return not completed


def collect(session: Session, row: WorkItem, new: bool) -> list[dict[str, Any]]:
    if not row.project_id:
        return []
    if row.id is None:
        row.id = str(uuid.uuid4())  # the column default runs only in the flush; the event names the row now
    source, external = item_source(row, _desk_projects(session, row.project_id))
    stamp = (row.last_source_updated_at or row.updated_at)
    base = {"workspace_id": row.project_id, "source": source, "subject_kind": "work_item", "subject_id": row.id,
            "external": external}
    if new:
        return [{**base, "type": CREATED, "dedupe_key": f"work_item:{row.id}:created", "data": _data(row, external),
                 "bulk": _first_sync(session, row)}]
    events = []
    status = _changed(row, _status_field(row))
    assignee = _changed(row, "assignee")
    if status:
        events.append({**base, "type": STATUS_CHANGED, "data": _data(row, external, {"status": status[0]}),
                       "dedupe_key": f"work_item:{row.id}:status:{status[1]}:{stamp}"})
    if assignee:
        events.append({**base, "type": ASSIGNED, "data": _data(row, external, {"assignee": assignee[0]}),
                       "dedupe_key": f"work_item:{row.id}:assignee:{assignee[1]}:{stamp}"})
    lane = _changed(row, "work_state")
    if lane:
        events.append({**base, "type": LANE_CHANGED, "data": _data(row, external, {"lane": lane[0]}),
                       # Octryx's own change moment: a synced item's source stamp stays put while its lane moves.
                       "dedupe_key": f"work_item:{row.id}:lane:{lane[1]}:{row.updated_at}"})
    if any(_changed(row, name) for name in CONTENT_FIELDS):
        events.append({**base, "type": UPDATED, "data": _data(row, external),
                       "dedupe_key": f"work_item:{row.id}:updated:{stamp}"})
    return events


def register_work_item_events() -> None:
    from .trigger_outbox import registered_row_events

    if collect in registered_row_events(WorkItem):
        return
    for type_, title in ((CREATED, "A new Work item"), (STATUS_CHANGED, "A Work item's status changes"),
                         (ASSIGNED, "A Work item is assigned"), (UPDATED, "A Work item changes")):
        # External by default: a Work item may come from a service desk; naming an internal source says otherwise.
        register_event_type(EventType(type_, title, "work_item", external=True))
    register_row_events(WorkItem, collect)


__all__ = ["ASSIGNED", "CREATED", "LANE_CHANGED", "STATUS_CHANGED", "UPDATED", "collect", "desk_projects",
           "is_external", "item_organization", "item_source", "register_work_item_events"]
