"""Run hooks required by the approval transaction."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval


@dataclass(frozen=True, slots=True)
class ApprovalPorts:
    # Locks the workflow run waiting for this approval, before the approval's own row is locked.
    claim_waiting_run: Callable[[AsyncSession, str], Awaitable[None]]
    approval_decided: Callable[[AsyncSession, Approval], Awaitable[None]]
