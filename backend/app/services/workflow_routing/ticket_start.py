"""Compatibility for saved confirmations. Never redirect an old write to another installation."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.compatibility.work import LEGACY_SOURCE
from app.connector_registry import provider_modules
from app.models import User, WorkItem

UNCERTAIN = "uncertain"


def source(start):
    return start.get("ticket_source") or (LEGACY_SOURCE if "ticket" not in start else None)


def binding(start=None):
    choices = provider_modules(point="workflow.start")
    if start is not None:
        return choices.get(source(start))
    return next(iter(choices.values())) if len(choices) == 1 else None


def named_project(adapter, message: str) -> str | None:
    match = adapter.PROJECT.search(message or "") if adapter else None
    return match.group(1).upper() if match else None


def required(start):
    adapter = binding(start)
    if adapter is None:
        raise ValueError("The original ticket connector is unavailable")
    return adapter


def settled(ticket):
    if ticket.get("state") != "dispatching":
        return dict(ticket)
    return {"state": UNCERTAIN, "error": "the call was interrupted"}


async def chat_workspace_item(db: AsyncSession, user: User, project_id: str, item: WorkItem | None
                              ) -> WorkItem | None:
    from ..secure_work.access import work_item_in_scope, work_scope_project_ids

    if item is None or not project_id or item.project_id != project_id:
        return None
    return item if work_item_in_scope(await work_scope_project_ids(db, user), item) else None
