"""What the ownership worker asks of the settlement it is given: when it runs and what it reports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

TRIGGER_STARTUP = "startup"
TRIGGER_SWEEP = "sweep"


@dataclass(frozen=True, slots=True)
class InterruptionSettlement:
    sessions: int
    attempts: int
    pruned_leases: int
    paused_runs: int = 0
    task_runs: int = 0
    chains: int = 0


class SettleInterruptedTurns(Protocol):
    async def __call__(self, db: AsyncSession, *, trigger: str) -> InterruptionSettlement: ...


__all__ = ["TRIGGER_STARTUP", "TRIGGER_SWEEP", "InterruptionSettlement", "SettleInterruptedTurns"]
