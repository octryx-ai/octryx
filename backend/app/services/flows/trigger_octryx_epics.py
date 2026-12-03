"""octryx.epic.done: a story entering the done lane names its Epic; after the flush the Epic's rollup (the Epic
progress rules) decides, so the event fires once per completion, again after a reopen and a new completion."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from ...models import WorkflowRun
from ...models.runtime.secure_work import WorkItem, WorkPullRequest
from .trigger_octryx import EPIC_DONE, SOURCE, changed, classification, workspace_of
from .trigger_outbox import register_flush_events, register_row_events
from .trigger_work_items import is_external

_EPICS = "trigger_octryx_epics"


def _done(work_state: str | None, pr_status: str | None = None) -> bool:
    from ..secure_work.epic_progress.rules import LANE_DONE, ChildFacts, child_lane

    return child_lane(ChildFacts(work_state=work_state or "", pr_status=pr_status)).lane == LANE_DONE


def _note(session: Session, workspace_id: str | None, epic_key: str | None) -> None:
    if workspace_id and epic_key:
        session.info.setdefault(_EPICS, set()).add((workspace_id, epic_key))


def collect_item(session: Session, item: WorkItem, new: bool) -> list[dict[str, Any]]:
    # Only a story entering done can complete its Epic; one leaving done never does.
    if not item.epic_key:
        return []
    moved = (None, item.work_state) if new else changed(item, "work_state")
    if moved and _done(moved[1]) and not _done(moved[0]):
        _note(session, item.project_id, item.epic_key)
    return []


def collect_pull_request(session: Session, pr: WorkPullRequest, new: bool) -> list[dict[str, Any]]:
    moved = (None, pr.status) if new else changed(pr, "status")
    if not moved or not pr.work_item_id or not _done(None, moved[1]) or _done(None, moved[0]):
        return []
    with session.no_autoflush:
        item = session.get(WorkItem, pr.work_item_id)
    if item is not None:
        _note(session, item.project_id, item.epic_key)
    return []


def _latest(session: Session, model: Any, ids: list[str]) -> dict[str, Any]:
    latest: dict[str, Any] = {}
    for row in session.execute(select(model).where(model.work_item_id.in_(ids)).order_by(model.created_at.asc())
                               ).scalars():
        latest[row.work_item_id] = row
    return latest


def _event(session: Session, workspace_id: str, epic_key: str) -> dict[str, Any] | None:
    from ..secure_work.epic_progress.rules import LANE_DONE, ChildFacts, child_lane, rollup

    epic = session.execute(select(WorkItem).where(WorkItem.project_id == workspace_id,
                                                  WorkItem.source_key == epic_key)).scalars().first()
    stories = list(session.execute(select(WorkItem).where(WorkItem.project_id == workspace_id,
                                                          WorkItem.epic_key == epic_key)).scalars())
    if epic is None or not stories:
        return None
    ids = [story.id for story in stories]
    runs, prs = _latest(session, WorkflowRun, ids), _latest(session, WorkPullRequest, ids)
    lanes = [child_lane(ChildFacts(
        work_state=story.work_state, run_status=runs[story.id].status if story.id in runs else None,
        pr_status=prs[story.id].status if story.id in prs else None,
        build_status=prs[story.id].build_status if story.id in prs else None)) for story in stories]
    summary = rollup(lanes)
    if summary[LANE_DONE] != summary["total"]:
        return None
    # A reopened story comes back with a newer stamp: its second completion is a new event, a replay is not.
    marks = sorted(f"{story.id}@{story.updated_at.isoformat() if story.updated_at else ''}" for story in stories)
    digest = hashlib.sha256("|".join(marks).encode()).hexdigest()[:16]
    return {"workspace_id": workspace_id, "type": EPIC_DONE, "source": SOURCE, "subject_kind": "work_item",
            "subject_id": epic.id, "dedupe_key": f"epic:{epic.id}:done:{digest}",
            "classification": classification(session, workspace_id),
            "external": is_external(epic, workspace_of(session, workspace_id)),
            "data": {"id": epic.source_key, "work_item_id": epic.id, "title": epic.title, "kind": "epic",
                     "status": f"{summary['done']} of {summary['total']} stories done", "children": summary,
                     "link": epic.source_url or f"/chat?area=work&work_item_id={epic.id}"}}


def collect_done_epics(session: Session) -> list[dict[str, Any]]:
    touched = session.info.pop(_EPICS, None)
    if not touched:
        return []
    with session.no_autoflush:
        found = [_event(session, workspace_id, epic_key) for workspace_id, epic_key in sorted(touched)]
    return [item for item in found if item is not None]


@event.listens_for(Session, "after_rollback")
def _drop_epics(session: Session) -> None:
    session.info.pop(_EPICS, None)


def register_epic_events() -> None:
    register_row_events(WorkItem, collect_item)
    register_row_events(WorkPullRequest, collect_pull_request)
    register_flush_events(collect_done_epics)


__all__ = ["collect_done_epics", "collect_item", "collect_pull_request", "register_epic_events"]
