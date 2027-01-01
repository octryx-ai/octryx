"""The database's clock, which deadlines shared between processes are compared against; unknown dialects fail closed."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .evidence_errors import EvidenceLedgerContractError
from .time_utils import utc_now


async def database_now(db: AsyncSession) -> datetime:
    dialect = getattr(getattr(db.get_bind(), "dialect", None), "name", None)
    if dialect == "sqlite":
        return utc_now()  # in-process: its clock is this process's clock
    if dialect != "postgresql":
        raise EvidenceLedgerContractError()
    # Naive UTC. ``clock_timestamp()``, because ``now()`` answers the transaction start.
    reading = await db.scalar(select(func.timezone("UTC", func.clock_timestamp(), type_=DateTime())))
    if type(reading) is not datetime or reading.tzinfo is not None:
        raise EvidenceLedgerContractError()
    return reading


__all__ = ["database_now"]
