"""The newest approvals a person may see, by status."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval, User
from .access import approval_visibility_clause


async def visible_approvals(db: AsyncSession, *, user: User, arguments: dict[str, Any]) -> dict[str, Any]:
    status_filter = str(arguments.get("status") or "pending").strip().lower()
    if status_filter not in {"pending", "approved", "rejected"}:
        raise HTTPException(status_code=400, detail="status must be pending, approved or rejected")
    query = select(Approval).where(Approval.status == status_filter)
    visible = await approval_visibility_clause(db, user.id)
    if visible is not None:
        query = query.where(visible)
    rows = (await db.execute(query.order_by(Approval.created_at.desc()).limit(50))).scalars().all()
    items = [
        {
            "id": row.id,
            "action": row.action,
            "status": row.status,
            "reason": row.reason,
            "session_id": row.session_id,
            "task_run_id": row.task_run_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        }
        for row in rows
    ]
    return {"items": items, "count": len(items), "status": status_filter}


__all__ = ["visible_approvals"]
