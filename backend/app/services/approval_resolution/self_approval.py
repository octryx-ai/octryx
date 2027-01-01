"""Approving one's own pending review in one step, where the governance rule allows it."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval
from ..governance import four_eyes
from . import resolution_service


async def self_approve_pending(db: AsyncSession, approval: Approval, *, actor_id: str) -> Approval:
    if await four_eyes.self_approval_source(db) is None or str(approval.requested_by or "") != str(actor_id):
        raise four_eyes.SelfApprovalRefusedError(four_eyes.REFUSAL_SELF_APPROVAL_NOT_ALLOWED)
    decided = await resolution_service.decide_pending_approval(
        db, approval_id=approval.id, resolved_by=actor_id, status="approved", reason=four_eyes.SELF_APPROVAL_REASON
    )
    if decided is None:
        raise four_eyes.SelfApprovalRefusedError(four_eyes.REFUSAL_NOT_PENDING)
    return decided


async def self_approve_review(db: AsyncSession, approval_id: str | None, *, actor_id: str) -> str:
    approval = await db.get(Approval, approval_id) if approval_id else None
    if approval is None:
        raise four_eyes.SelfApprovalRefusedError(four_eyes.REFUSAL_REVIEW_MISSING)
    await self_approve_pending(db, approval, actor_id=actor_id)
    return approval.id


__all__ = ["self_approve_pending", "self_approve_review"]
