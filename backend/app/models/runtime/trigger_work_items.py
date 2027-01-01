"""Work item events from the row's own change in its flush: every writer (each intake, connector activity, a run) emits
work_item.created / status_changed / assigned / updated, so every synced system triggers flows with no own code."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from sqlalchemy import event, func, inspect, select
from sqlalchemy.orm import Mapper, Session

from ...connector_registry import provider_modules
from ...time_utils import utc_now
from ..project.project import Project
from .secure_work import WorkItem, WorkItemSyncRun
from .trigger_outbox import register_row_events, registered_row_events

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
    modules = provider_modules("work_events", point="work.events")
    return {key for rules in modules.values() if hasattr(rules, "desk_projects")
            for key in rules.desk_projects(project)}



def _desk_projects(session: Session, workspace_id: str) -> set[str]:
    # Past the data viewer, on the flush's own connection: a flush may come before a request has its viewer.
    config = session.connection().execute(select(Project.config).where(Project.id == workspace_id)).scalar()
    return desk_projects(SimpleNamespace(config=config))


def item_source(row: WorkItem, desk: set[str]) -> tuple[str, bool]:
    # (source key, from outside the company): a service desk or another system is the customer's.
    if row.source_type == "platform":
        return "octryx", False
    rules = provider_modules("work_events", point="work.events").get(row.source_type)
    if rules is not None and hasattr(rules, "item_source"):
        return rules.item_source(row, desk)
    return str(row.source_type or ""), True


def is_external(row: Any, project: Any) -> bool:
    # Whether the item's own content (title, error, comments) came from outside the company.
    return row is not None and item_source(row, desk_projects(project))[1]


def item_organization(row: WorkItem) -> dict[str, Any] | None:
    # A tracker keeps the mapped Organizations field at the top; an intake source keeps its fields under its own type.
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


# Work item events belong to the model: any process that maps the models (the app, a worker, a script) emits them.
@event.listens_for(Mapper, "after_configured")
def register_work_item_events() -> None:
    # Mappers may be configured more than once; a second collector would write every event twice.
    if collect not in registered_row_events(WorkItem):
        register_row_events(WorkItem, collect)


__all__ = ["ASSIGNED", "CONTENT_FIELDS", "CREATED", "LANE_CHANGED", "STATUS_CHANGED", "UPDATED", "collect",
           "desk_projects", "is_external", "item_organization", "item_source", "register_work_item_events"]
