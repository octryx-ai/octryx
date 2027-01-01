"""Resolve requests and apply the caller's access rules before a sessionless decision."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval
from ..approval.access import APPROVAL_NOT_FOUND_DETAIL, require_sessionless_approval_access
from ..approval.errors import approval_already_resolved
from ..workflow_runs.approvals import decide_pending_approval


async def resolve_approval_request(
    db: AsyncSession,
    *,
    approval_id: str,
    resolved_by: str,
    status: str,
    reason: str | None = None,
) -> Approval | None:
    decided = await decide_pending_approval(
        db, approval_id=approval_id, resolved_by=resolved_by, status=status, reason=reason
    )
    if decided is not None:
        return decided
    return (await db.execute(select(Approval).where(Approval.id == approval_id))).scalar_one_or_none()


async def decide_sessionless_approval(
    db: AsyncSession, *, approval: Approval, decider_id: str, decision: str, reason: str | None
) -> Approval:
    if approval.session_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=APPROVAL_NOT_FOUND_DETAIL)
    await require_sessionless_approval_access(db, approval=approval, user_id=decider_id)
    if approval.status != "pending":
        raise approval_already_resolved()
    decided = await decide_pending_approval(
        db, approval_id=approval.id, resolved_by=decider_id, status=decision, reason=reason
    )
    if decided is None:
        raise approval_already_resolved()
    await db.commit()
    return decided


__all__ = ["decide_sessionless_approval", "resolve_approval_request"]
