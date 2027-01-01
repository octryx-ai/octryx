"""How a session reports the end of a turn: a failed or stopped one to the owner of the work it did, a completed one to
the owner of what is kept of it."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class UnfinishedTurnHandler(Protocol):
    async def __call__(
        self, db: AsyncSession, /, *, session_id: str, run_status: str, reason: str | None
    ) -> object: ...


class CompletedTurnHandler(Protocol):
    # Called in the background after the turn's end state is committed, with sessions of its own.
    async def __call__(self, *, session_factory: Callable[[], Any], session_id: str) -> object: ...


async def report_unfinished_turn(
    db: AsyncSession, handler: UnfinishedTurnHandler, *, session_id: str, run_status: str, reason: str | None
) -> None:
    try:
        await handler(db, session_id=session_id, run_status=run_status, reason=reason)
    except Exception:  # noqa: BLE001 - the owner's failure must not break the end of the turn
        logger.exception("coding_pipeline_session_sync_failed", extra={"session_id": session_id})


__all__ = ["CompletedTurnHandler", "UnfinishedTurnHandler", "report_unfinished_turn"]
