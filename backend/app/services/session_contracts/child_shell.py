"""Shell restrictions for plan turns and read-only or path-scoped children."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from .child_limits import READ_ONLY_MODE
from .child_tasks import child_task


async def restricts_shell(db: AsyncSession, job: Any) -> bool:
    # A plan turn, a read-only or a path-scoped child: an engine's interactive shell input would pass no hook.
    if job.turn_permission_mode == READ_ONLY_MODE:
        return True
    task = child_task(await db.get(Session, job.session_id)) or {}
    return bool(task.get("read_only") or task.get("paths"))


__all__ = ["restricts_shell"]
