"""Candidate devices and observed seat allowance for a person."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, UserDevice
from ...models.runtime.agent_presence import AgentPresence
from .seat_engines import PROFILE_SEAT

SEAT_EXHAUSTED_PCT = 99.0


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


async def seat_exhausted(db: AsyncSession, user_id: str) -> bool:
    row = (await db.execute(select(AgentPresence).where(
        AgentPresence.user_id == user_id, AgentPresence.profile == PROFILE_SEAT,
        AgentPresence.allowance_updated_at.is_not(None),
    ).order_by(AgentPresence.allowance_updated_at.desc()).limit(1))).scalar_one_or_none()
    if row is None:
        return False
    now = datetime.now(UTC)
    if row.allowance_status == "rejected":
        return True
    for pct, resets_at in ((row.five_hour_pct, row.five_hour_resets_at), (row.seven_day_pct, row.seven_day_resets_at)):
        reset = _aware(resets_at)
        if pct is not None and pct >= SEAT_EXHAUSTED_PCT and (reset is None or reset > now):
            return True
    return False


def _any_folder(device: UserDevice) -> str:
    return next((str(folder) for folder in device.folders or [] if str(folder).strip()), "")


async def folderless_devices(db: AsyncSession, user: User, known: list[UserDevice]) -> list[tuple[UserDevice, str]]:
    from ...models.security.device import DEVICE_STATUS_ACTIVE

    devices = (await db.execute(select(UserDevice).where(
        UserDevice.owner_user_id == user.id, UserDevice.status == DEVICE_STATUS_ACTIVE,
    ).order_by(UserDevice.name))).scalars().all()
    ids = {device.id for device in known}
    return [(device, _any_folder(device)) for device in devices if device.id not in ids and _any_folder(device)]
