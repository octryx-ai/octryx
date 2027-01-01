"""What workflow runs left on a Work item: its confirmed triage, its pull requests and its documentation pages."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun, WorkItemDocument, WorkPullRequest
from .triage_routes import TRIAGE_WORKFLOW_KEY

MAX_LISTED = 20


async def confirmed_ready(db: AsyncSession, work_item_id: str | None) -> bool:
    if not work_item_id:
        return False
    row = (await db.execute(select(WorkflowRun.id).where(
        WorkflowRun.work_item_id == work_item_id, WorkflowRun.workflow_key == TRIAGE_WORKFLOW_KEY,
        WorkflowRun.status == "completed", WorkflowRun.outcome == "done").limit(1))).first()
    return row is not None


async def item_pull_requests(db: AsyncSession, work_item_id: str) -> list[dict[str, Any]]:
    rows = (await db.execute(
        select(WorkPullRequest).where(WorkPullRequest.work_item_id == work_item_id)
        .order_by(WorkPullRequest.created_at.desc()).limit(MAX_LISTED)
    )).scalars().all()
    return [{"url": row.pr_url, "state": row.status, "session_id": row.session_id, "run_id": row.run_id}
            for row in rows]


async def documentation_pages(db: AsyncSession, work_item_id: str) -> list[dict[str, Any]]:
    rows = (await db.execute(select(WorkItemDocument).where(WorkItemDocument.work_item_id == work_item_id)
                             .order_by(WorkItemDocument.updated_at.desc()))).scalars().all()
    return [{"provider": row.provider, "space_key": row.space_key, "page_id": row.page_id, "title": row.title,
             "url": row.url, "version": row.version, "run_id": row.run_id,
             "updated_at": row.updated_at.isoformat() if row.updated_at else None} for row in rows]


__all__ = ["MAX_LISTED", "confirmed_ready", "documentation_pages", "item_pull_requests"]
