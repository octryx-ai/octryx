"""The workflow operations a device channel can request. The channel owns sequencing and transactions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from ...models import DeviceJob

WIP_EVENTS = frozenset({"wip_pushed", "wip_failed"})


class DeviceWorkflows(Protocol):
    async def thread_offer(self, db: AsyncSession, job: DeviceJob) -> dict[str, Any]: ...

    async def launcher_step(self, db: AsyncSession, job: DeviceJob) -> bool: ...

    async def slot_free(self, db: AsyncSession, session_id: str | None) -> bool: ...

    async def slot_free_sessions(self, db: AsyncSession, session_ids: list[str]) -> set[str]: ...

    async def push_before_event(self, db: AsyncSession, job: DeviceJob) -> bool: ...

    async def record_wip(self, db: AsyncSession, job: DeviceJob, body: dict[str, Any]) -> None: ...

    async def approval_requested(self, db: AsyncSession, job: DeviceJob) -> bool: ...

    async def resume_for_device(self, db: AsyncSession, device_id: str) -> list[str]: ...

    async def advance_due(self, db: AsyncSession) -> list[str]: ...

    async def turn_ended(self, db: AsyncSession, job: DeviceJob, *, failure: str | None, said: str = "",
                         rejected: bool = False, seat_rate_limits: Any = None, stalled: bool = False) -> None: ...

    async def large_outputs(self, db: AsyncSession, session_id: str, tools: list[Any]) -> None: ...
