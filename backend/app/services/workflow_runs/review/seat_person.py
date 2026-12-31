"""Whose seat reviews a run, and on which of the person's devices."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import User, WorkflowRun
from ...devices.seat_availability import folderless_devices

SOURCE_REQUESTER = "requester"


async def seat_person(db: AsyncSession, run: WorkflowRun) -> tuple[User | None, str]:
    from ...review_seats import bot_seat_person, is_bot_run

    if is_bot_run(run):
        chosen = await bot_seat_person(db, run)
        return (chosen.user, chosen.source) if chosen is not None else (None, "")
    return (await db.get(User, run.requested_by) if run.requested_by else None), SOURCE_REQUESTER


async def seat_phases(db: AsyncSession, run: WorkflowRun) -> list[list[tuple[User, str]]]:
    from ...review_seats import bot_seat_phases, is_bot_run

    if is_bot_run(run):
        return [[(person.user, person.source) for person in phase] for phase in await bot_seat_phases(db, run)]
    user = await db.get(User, run.requested_by) if run.requested_by else None
    return [[(user, SOURCE_REQUESTER)]] if user is not None else []


__all__ = ["SOURCE_REQUESTER", "folderless_devices", "seat_person", "seat_phases"]
