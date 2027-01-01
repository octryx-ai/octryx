"""Hold interrupted sessions while startup recovery decides about them."""

from __future__ import annotations

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...database_time import database_now
from ...models import ContextCheckpoint, Session
from ...models.runtime.durable_runtime import RECOVERY_POLICY_AUTO_RETRY
from ...models.runtime.process_lease import RuntimeProcessLease


async def lock_interrupted_sessions(db: AsyncSession) -> list[str]:
    # Recheck ownership after locking. Later takeovers must wait until recovery commits.
    now = await database_now(db)
    owner_is_live = exists().where(
        RuntimeProcessLease.id == Session.turn_owner_process_id, RuntimeProcessLease.expires_at > now
    )
    has_checkpoint = exists().where(
        ContextCheckpoint.session_id == Session.id, ContextCheckpoint.status == "active"
    )
    rows = await db.scalars(
        select(Session.id)
        .where(Session.run_status == "in_progress", Session.recovery_policy == RECOVERY_POLICY_AUTO_RETRY,
               has_checkpoint, ~owner_is_live)
        .order_by(Session.id)  # one order for every starting process: no deadlock between them
        .limit(100)
        .with_for_update(of=Session)
    )
    return list(rows)


__all__ = ["lock_interrupted_sessions"]
