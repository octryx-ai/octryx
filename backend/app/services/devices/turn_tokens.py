"""A device turn's ``token_profile`` as it arrives: counted by :mod:`app.metrics.token_metrics`, then handed to the
run's memory, which learns from its large outputs."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...metrics.token_metrics import observe_turn
from ...metrics.token_split import Turn
from ...runtime_lifecycle import get_platform_runtime

logger = logging.getLogger(__name__)


async def observe(db: AsyncSession, job: Any, body: dict[str, Any]) -> None:
    turn = observe_turn(db, job, body)
    if turn is not None:
        await _learn(db, str(job.session_id), turn)


async def _learn(db: AsyncSession, session_id: str, turn: Turn) -> None:

    if not turn.measured:
        return
    try:
        async with db.begin_nested():
            await get_platform_runtime().device_workflows.large_outputs(db, session_id, turn.tools)
    except Exception:  # noqa: BLE001 - what the memory misses never costs the device's event
        logger.warning("run_memory_large_output_failed", exc_info=True)


__all__ = ["observe"]
