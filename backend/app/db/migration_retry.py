"""Recover a transactional PostgreSQL upgrade after a connection loss."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.exc import DBAPIError

_log = logging.getLogger("alembic.env")
_DELAYS = (2, 4, 8, 16, 30, 30, 30)


def _disconnected(error: Exception) -> bool:
    # asyncpg raises directly on connect. SQLAlchemy wraps errors during DDL.
    cause = error.orig if isinstance(error, DBAPIError) else error
    return isinstance(cause, (ConnectionRefusedError, ConnectionResetError)) or getattr(cause, "sqlstate", None) in {
        "08003",
        "08006",
        "57P01",
        "57P02",
        "57P03",
    }


async def upgrade_with_reconnect(upgrade: Callable[[], Awaitable[None]]) -> None:
    # Every attempt must acquire the schema lock and read the current revision anew.
    for attempt, delay in enumerate(_DELAYS):
        try:
            await upgrade()
            return
        except Exception as exc:
            # An incorrect host or port should still fail fast on first launch.
            if not _disconnected(exc) or (attempt == 0 and isinstance(exc, ConnectionRefusedError)):
                raise
            _log.warning("PostgreSQL connection interrupted during upgrade. Retrying in %s seconds.", delay)
        await asyncio.sleep(delay)
    await upgrade()
