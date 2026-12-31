"""The pending approvals a person may decide: one circle for the phone list and the push."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval, User
from .access import approval_visibility_clause, require_sessionless_approval_access


async def may_decide(db: AsyncSession, approval: Approval, user_id: str) -> bool:
    from ..session_contracts.paused_turns import require_approval_decision_access

    try:
        if approval.session_id:
            await require_approval_decision_access(db, approval=approval, user_id=user_id)
        else:
            await require_sessionless_approval_access(db, approval=approval, user_id=user_id)
    except HTTPException:
        return False
    return True


async def decidable_approvals(db: AsyncSession, user: User, *, limit: int) -> list[Approval]:
    query = select(Approval).where(Approval.status == "pending")
    visible = await approval_visibility_clause(db, user.id)
    if visible is not None:
        query = query.where(visible)
    found: list[Approval] = []
    for approval in (await db.execute(query.order_by(Approval.created_at.desc()))).scalars():
        if await may_decide(db, approval, user.id):
            found.append(approval)
            if len(found) >= limit:
                break
    return found


__all__ = ["decidable_approvals", "may_decide"]
