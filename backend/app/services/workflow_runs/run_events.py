"""What a run, its pull requests and its checks tell the trigger outbox: a run fails or pauses, a pull request opens, a
check turns red. Collected from the row's change in its flush, so every writer of these rows emits."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from sqlalchemy import event, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ...models import Project, WorkflowRun
from ...models.runtime.secure_work import WorkItem, WorkPullRequest
from ...models.runtime.trigger_outbox import (
    current_run,
    register_flush_events,
    register_row_events,
    registered_row_events,
    session_cause,
)
from ...models.runtime.trigger_work_items import is_external
from ...time_utils import utc_now
from .states import OUTCOME_BLOCKED, STATUS_COMPLETED, STATUS_FAILED, STATUS_PAUSED

SOURCE = "octryx"
RUN_FAILED, RUN_PAUSED = "octryx.run.failed", "octryx.run.paused"
PR_OPENED, CHECK_RED = "octryx.pull_request.opened", "octryx.check.red"
# The enclosing run is the second cause checked by trigger loop protection.
WITHIN_RUN_KEY = "caused_within_run"
_REDS = "trigger_octryx_reds"


def changed(row: Any, name: str) -> tuple[Any, Any] | None:
    history = inspect(row).attrs[name].history
    before = history.deleted[0] if history.deleted else None
    after = history.added[0] if history.added else None
    return (before, after) if history.has_changes() and before != after else None


def workspace_level(project: Project | None) -> str | None:
    from ..data_policy_contract import DATA_POLICY_CONFIG_KEY
    from ..model_gateway.data_policy.classification import resolve_data_classification

    policy = dict(project.config or {}).get(DATA_POLICY_CONFIG_KEY) if project is not None else None
    return resolve_data_classification(project_data_policy=policy).classification or None


def _labels(session: Session, model: Any, row_id: str | None, *columns: Any) -> SimpleNamespace | None:
    # Past the data viewer, on the flush's own connection: a flush may come before a request has its viewer, and
    # only the row's own labels are read (data class, desk binding, item system), never shown to anyone.
    found = session.connection().execute(select(*columns).where(model.id == row_id)).first() if row_id else None
    return SimpleNamespace(**found._mapping) if found is not None else None


def workspace_of(session: Session, workspace_id: str | None) -> SimpleNamespace | None:
    return _labels(session, Project, workspace_id, Project.config)


def classification(session: Session, workspace_id: str | None) -> str | None:
    return workspace_level(workspace_of(session, workspace_id))


def item_external(session: Session, work_item_id: str | None) -> bool:
    # Content of a run, a pull request or an epic is the customer's when its Work item came from outside.
    item = _labels(session, WorkItem, work_item_id, WorkItem.project_id, WorkItem.source_type,
                   WorkItem.source_project_key)
    return item is not None and is_external(item, workspace_of(session, item.project_id))


def cause(session: Session, fallback: str | None = None) -> str | None:
    return current_run() or session_cause(session) or fallback


def within(session: Session, run_id: str) -> dict[str, str]:
    # A run's own event names that run as its cause; the run whose step it happened in, if another, goes along.
    ambient = cause(session)
    return {WITHIN_RUN_KEY: ambient} if ambient and ambient != run_id else {}


def _run_link(run_id: str) -> str:
    return f"/chat?area=work&work_view=runs&run_id={run_id}"


def _run_data(run: WorkflowRun, status: str) -> dict[str, Any]:
    return {"id": run.id, "title": run.title or run.workflow_key, "kind": run.workflow_key, "status": status,
            "workflow_key": run.workflow_key, "node": run.current_node_id, "link": _run_link(run.id)}


def collect_run(session: Session, run: WorkflowRun, new: bool) -> list[dict[str, Any]]:
    moved = None if new or not run.project_id else changed(run, "status")
    # A flow's failed step ends its run at Stopped, completed as blocked: to the people waiting on it, that run failed.
    if moved is not None and moved[1] == STATUS_COMPLETED and run.outcome == OUTCOME_BLOCKED:
        moved = (moved[0], STATUS_FAILED)
    if moved is None or moved[1] not in (STATUS_FAILED, STATUS_PAUSED):
        return []
    base = {"workspace_id": run.project_id, "source": SOURCE, "subject_kind": "run", "subject_id": run.id,
            "classification": classification(session, run.project_id), "caused_by_run": run.id,
            "external": item_external(session, run.work_item_id)}
    also = within(session, run.id)
    if moved[1] == STATUS_FAILED:
        error = str(run.last_error or "")[:500] or None
        return [{**base, "type": RUN_FAILED, "dedupe_key": f"run:{run.id}:failed",
                 "data": {**_run_data(run, STATUS_FAILED), "error": error, **also}}]
    pause = dict(dict(run.node_state or {}).get("pause") or {})
    at = utc_now().isoformat()
    return [{**base, "type": RUN_PAUSED, "dedupe_key": f"run:{run.id}:paused:{run.pause_reason}:{at}",
             "data": {**_run_data(run, str(run.pause_reason or STATUS_PAUSED)), "pause_reason": run.pause_reason,
                      "needed": pause.get("cause"), "message": str(pause.get("message") or "")[:500] or None,
                      "paused_at": at, **also}}]


def _pr_data(session: Session, pr: WorkPullRequest) -> dict[str, Any]:
    with session.no_autoflush:
        item = session.get(WorkItem, pr.work_item_id) if pr.work_item_id else None
    return {"id": pr.pr_key or f"{pr.repository_slug}#{pr.pr_id}", "pull_request_id": pr.id,
            "title": pr.title or pr.pr_url, "status": pr.status, "repository": pr.repository_slug,
            "number": pr.pr_id, "branch": pr.source_branch, "link": pr.pr_url,
            "assignee": item.assignee if item is not None else None,
            "work_item": item.source_key if item is not None else None}


def _head(pr: WorkPullRequest) -> str:
    host = dict(dict(pr.raw_summary_json or {}).get("host") or {})
    stamp = pr.source_updated_at or pr.last_synced_at or utc_now()
    return str(host.get("head_commit") or stamp.isoformat())


def collect_pull_request(session: Session, pr: WorkPullRequest, new: bool) -> list[dict[str, Any]]:
    if not pr.scope_key:
        return []
    opened = (pr.status or "open") == "open" if new else (changed(pr, "status") or (None, None))[1] == "open"
    red = pr.build_status == "failed" if new else (changed(pr, "build_status") or (None, None))[1] == "failed"
    if not (opened or red):
        return []
    if pr.id is None:
        pr.id = str(uuid.uuid4())  # the column default runs only in the flush; the event names the row now
    data = _pr_data(session, pr)
    base = {"workspace_id": pr.scope_key, "source": SOURCE, "data": data,
            "classification": classification(session, pr.scope_key), "caused_by_run": cause(session, pr.run_id),
            "external": item_external(session, pr.work_item_id)}
    events = []
    if opened:
        events.append({**base, "type": PR_OPENED, "subject_kind": "pull_request", "subject_id": pr.id,
                       "dedupe_key": f"pr:{pr.id}:opened"})
    if red:
        head = _head(pr)
        events.append({**base, "type": CHECK_RED, "subject_kind": "check", "subject_id": pr.id,
                       "dedupe_key": f"check:pr:{pr.id}:build:{head}",
                       "data": {**data, "kind": "build", "name": "build", "status": "failed", "head": head}})
    return events


def check_red(db: AsyncSession, run: WorkflowRun, *, kind: str, node_id: str | None, name: str,
              head: str = "") -> None:
    # A red recorded inside a run's own step (its pipeline, a gate): written with the step's next flush, in any
    # process, whether or not it loaded the flows.
    register_run_events()
    if not run.project_id:
        return
    head = head or utc_now().isoformat()
    check_id = f"check:run:{run.id}:{kind}:{node_id or ''}"
    db.sync_session.info.setdefault(_REDS, []).append({
        "workspace_id": run.project_id, "type": CHECK_RED, "source": SOURCE, "subject_kind": "check",
        "subject_id": run.id, "dedupe_key": f"{check_id}:{head}", "caused_by_run": run.id,
        "work_item_id": run.work_item_id,
        "data": {"id": check_id, "title": f"{name} of {run.title or run.workflow_key}", "kind": kind, "name": name,
                 "status": "red", "head": head, "node": node_id, "run_id": run.id, "link": _run_link(run.id),
                 **within(db.sync_session, run.id)}})


def _queued_reds(session: Session) -> list[dict[str, Any]]:
    # The Workspace's level is read here, in the flush: the step that noted the red may not do IO of its own.
    return [{**{key: value for key, value in red.items() if key != "work_item_id"},
             "classification": classification(session, red["workspace_id"]),
             "external": item_external(session, red.get("work_item_id"))} for red in session.info.pop(_REDS, [])]


def _drop_reds(session: Session) -> None:
    session.info.pop(_REDS, None)


def register_run_events() -> None:
    # Called by whoever needs the events, never on import; a second collector would write every event twice.
    if collect_run in registered_row_events(WorkflowRun):
        return
    register_row_events(WorkflowRun, collect_run)
    register_row_events(WorkPullRequest, collect_pull_request)
    register_flush_events(_queued_reds)
    event.listen(Session, "after_rollback", _drop_reds)


__all__ = ["CHECK_RED", "PR_OPENED", "RUN_FAILED", "RUN_PAUSED", "SOURCE", "WITHIN_RUN_KEY", "cause", "changed",
           "check_red", "classification", "collect_pull_request", "collect_run", "item_external",
           "register_run_events", "within", "workspace_level", "workspace_of"]
