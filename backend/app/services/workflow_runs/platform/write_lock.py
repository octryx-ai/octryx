"""One worker at a time decides whether a matching external write may start (``external_writes``)."""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun


def _lock_key(run: WorkflowRun, slot: str) -> int:
    scope = json.dumps(["external_write", run.project_id, run.work_item_id, run.workflow_key, slot])
    return int.from_bytes(hashlib.sha256(scope.encode("utf-8")).digest()[:8], "big", signed=True)


async def lock_matching_writes(db: AsyncSession, run: WorkflowRun, slot: str) -> None:
    await db.flush()
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(select(func.pg_advisory_xact_lock(_lock_key(run, slot))))


__all__ = ["lock_matching_writes"]
