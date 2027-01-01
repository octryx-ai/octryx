"""Start a workflow run for a Work item in a chat session of its own (``workflow_run_contracts.work_item_runs``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, User, WorkflowRun, WorkItem
from .records import new_chat_session, start_run, ticket_key_of


async def start_work_item_run(db: AsyncSession, *, user: User, item: WorkItem, workflow_key: str,
                              context: dict[str, Any]) -> tuple[WorkflowRun, Session]:
    session = await new_chat_session(db, user, item.project_id)
    run = await start_run(db, user=user, workflow_key=workflow_key, project_id=item.project_id,
                          work_item_id=item.id, session=session, ticket_key=ticket_key_of(item), context=context)
    return run, session


__all__ = ["start_work_item_run"]
