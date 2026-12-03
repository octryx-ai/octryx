"""Whether people may write a flow from words on their own seat. The gateway stays the default; each person chooses the
seat per generation (``use_seat``), and only while this allows it."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

CONFIG_KEY = "flows.allow_seat_generation"
SETTING_KEY = "allow_seat_generation"  # its name in the admin runtime settings
_DESCRIPTION = ("Whether people may generate a flow from words on their own seat (their device) instead of the "
                "company default model. Allowed unless set to false.")


def shown_value(raw: Any) -> bool:
    # Unset is allowed; any stored value other than "true" keeps the seat closed rather than guessing.
    return raw is None or str(raw).strip().lower() == "true"


async def seat_generation_allowed(db: AsyncSession) -> bool:
    from ..system_config.values import get_system_config_value

    return shown_value(await get_system_config_value(db, CONFIG_KEY))


async def apply_allow_seat_generation_setting(db: AsyncSession, *, payload: dict[str, Any]) -> None:
    from ..system_config.values import set_system_config_value

    if SETTING_KEY not in payload:
        return
    value = payload.get(SETTING_KEY)
    if not isinstance(value, bool):
        raise HTTPException(status_code=400, detail={
            "code": "invalid_runtime_setting", "key": SETTING_KEY, "allowed": [True, False],
            "message": f"{SETTING_KEY} must be true or false"})
    await set_system_config_value(db, key=CONFIG_KEY, value="true" if value else "false", description=_DESCRIPTION)


__all__ = ["CONFIG_KEY", "SETTING_KEY", "apply_allow_seat_generation_setting", "seat_generation_allowed",
           "shown_value"]
