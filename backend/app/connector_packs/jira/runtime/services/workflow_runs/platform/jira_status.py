"""A changed Jira status, delivered to the runs that watch the issue's Work state."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.runtime.secure_work import WorkItem
from ..watch_events import WatchEvent
from ..watch_matching import same_value
from .availability import condition_available

JIRA_STATUS = "jira.status"


async def work_state_for_jira_status(
    db: AsyncSession, ticket_key: str, status: str, *, project_id: str | None = None
) -> str:
    from ...secure_work.lifecycle_transitions import default_workflow_for_item
    from ...secure_work.sync_policy import mapped_status

    query = select(WorkItem).where(WorkItem.source_key == ticket_key)
    if project_id is not None:
        query = query.where(WorkItem.project_id == project_id)
    item = (await db.execute(query)).scalars().first()
    workflow = await default_workflow_for_item(db, item) if item is not None else None
    for state, mapping in dict(getattr(workflow, "mappings_json", None) or {}).items():
        if isinstance(mapping, dict) and same_value(mapped_status(mapping), status):
            return str(state)
    return ""


async def deliver_jira_change(db: AsyncSession, payload: dict[str, Any], *, project_id: str) -> list[str]:
    from .. import watch

    key, status = str(payload.get("key") or ""), str(payload.get("status") or "")
    if not key or not status or not condition_available(JIRA_STATUS):
        return []
    work_state = await work_state_for_jira_status(db, key, status, project_id=project_id)
    if not work_state:
        return []
    return await watch.deliver_event(db, WatchEvent(JIRA_STATUS, ticket_key=key, work_state=work_state),
                                     source="jira_change", project_id=project_id)


__all__ = ["JIRA_STATUS", "deliver_jira_change", "work_state_for_jira_status"]
