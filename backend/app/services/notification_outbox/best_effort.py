from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ..error_facts import error_type

logger = logging.getLogger(__name__)


async def queue_best_effort(db: AsyncSession, enqueue: Callable[..., Awaitable[object]], **values: Any) -> None:
    """Runs ``enqueue`` in a savepoint: a refused delivery is logged and the caller's transaction stays usable."""
    # The caller's own pending rows are written first: an error in them is the caller's, not a delivery's.
    await db.flush()
    try:
        await ensure_savepoint_transaction(db)
        async with db.begin_nested():
            await enqueue(db, **values)
    except Exception as exc:  # Outbound delivery is best effort: the caller's own work goes on without it.
        logger.warning("notification_queueing_failed error_type=%s", error_type(exc))
