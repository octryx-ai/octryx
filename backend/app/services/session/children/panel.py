"""The child sessions of a thread as its panel shows them, and the panel's cancel."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from .budget import child_spend
from .cancel import cancel_children
from .slots import child_task, children_of


async def children_panel(db: AsyncSession, *, session_id: str, user_id: str) -> dict[str, Any]:
    from ..collaboration import require_session_access

    parent, _role = await require_session_access(db, session_id=session_id, user_id=user_id)
    rows = []
    for child in await children_of(db, parent.id):
        task = child_task(child) or {}
        rows.append({
            "session_id": child.id, "title": task.get("title"), "state": task.get("state"),
            "reason": task.get("reason"), "read_only": bool(task.get("read_only")),
            "paths": list(task.get("paths") or []),
            "budget_usd": task.get("budget_usd"), "spent_usd": str(await child_spend(db, child)),
            "report": task.get("result") or "", "report_withheld": task.get("report_withheld"),
        })
    return {"session_id": parent.id, "children": rows}


def panel_session_ids(body: Mapping[str, Any]) -> list[str] | None:
    # Only a missing key cancels all: a malformed list must never widen to every child.
    if "session_ids" not in body:
        return None
    raw = body["session_ids"]
    if not isinstance(raw, list) or not raw or not all(isinstance(item, str) and item for item in raw):
        raise HTTPException(status_code=422, detail={
            "state": "needs_clarification", "reason": "session_ids_invalid",
            "message": "session_ids must be a non-empty list of child session ids; leave it out to cancel all."})
    return raw


async def cancel_from_panel(db: AsyncSession, *, session_id: str, user_id: str,
                            session_ids: list[str] | None) -> dict[str, Any]:
    from ..collaboration import require_session_access

    parent, _role = await require_session_access(db, session_id=session_id, user_id=user_id, require_write=True)
    answer = await cancel_children(db, parent=parent, user_id=user_id, session_ids=session_ids)
    await db.commit()
    return answer


__all__ = ["cancel_from_panel", "children_panel", "panel_session_ids"]
