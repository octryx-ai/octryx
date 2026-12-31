"""Shared access context. The owning gate still decides its additional rights and public refusal."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ..data_access import current_viewer
from ..policy_mode import active_mode

# The channel denials have always been logged on; log filters name it.
logger = logging.getLogger("app.services.project.access_decision")


@dataclass(frozen=True, slots=True)
class AccessDecision:
    actor_id: str | None = field(repr=False)
    workspace_id: str | None = field(repr=False)
    source_id: str | None = field(repr=False)
    action: str
    reason: str
    policy_mode: str

    @property
    def allowed(self) -> bool:
        return self.reason == "allowed"


def outside_binding(actor_id: str | None, workspace_id: str | None) -> bool:
    viewer = current_viewer()
    bound = getattr(viewer, "workspace_id", None)
    return bool(bound and getattr(viewer, "user_id", None) == actor_id and workspace_id != bound)


def decision(actor_id: str | None, workspace_id: str | None, action: str, *, allowed: bool,
             refusal: str, source_id: str | None = None) -> AccessDecision:
    reason = "allowed" if allowed else refusal
    if outside_binding(actor_id, workspace_id):
        reason = "outside_workspace_binding"
    result = AccessDecision(actor_id, workspace_id, source_id, action, reason, active_mode())
    if not result.allowed:
        # Actions and reasons are fixed by the gates. No identities, keys or requested identifiers in logs.
        logger.info("access_denied action=%s reason=%s policy_mode=%s", action, reason, result.policy_mode)
    return result


async def active_identity(db: AsyncSession, user_id: str) -> bool:
    # A cached ORM user may predate account deactivation during a long-lived session.
    return (await db.scalar(select(User.is_active).where(User.id == user_id))) is True


__all__ = ["AccessDecision", "active_identity", "decision", "outside_binding"]
