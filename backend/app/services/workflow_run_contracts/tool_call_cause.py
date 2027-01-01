"""The cause a chat session's tool call gives the changes it makes: the run that session belongs to."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.trigger_outbox import current_run, running
from . import session_runs


@asynccontextmanager
async def tool_call_cause(context: Any) -> AsyncIterator[None]:
    # A tool called from a chat session (a device phase's engine) acts for the run that session belongs to.
    db, session_id = getattr(context, "db", None), getattr(context, "session_id", None)
    if not isinstance(db, AsyncSession) or not session_id or current_run():
        yield
        return
    run = await session_runs.run_for_session(db, session_id)
    with running(run.id if run else None, db, session_id=session_id):
        yield


__all__ = ["tool_call_cause"]
