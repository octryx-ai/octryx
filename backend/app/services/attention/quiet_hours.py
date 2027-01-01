"""Quiet hours of the companion: when they are active (their stored shape: ``notification_quiet_hours``)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..notification_quiet_hours import DEFAULT, QuietHoursError, normalize


def _at(day: datetime, hhmm: str) -> datetime:
    hour, minute = (int(part) for part in hhmm.split(":"))
    return datetime.combine(day.date(), time(hour, minute), tzinfo=day.tzinfo)


def quiet_state(value: Any, *, now: datetime) -> dict[str, Any]:
    try:
        hours = normalize(value) if value else None
    except QuietHoursError:
        hours = None
    if not hours or not hours["enabled"]:
        return {"active": False, "until": None}
    local = now.astimezone(ZoneInfo(hours["timezone"]))
    start, end = _at(local, hours["start"]), _at(local, hours["end"])
    if start <= end:  # a window within one day
        active, until = start <= local < end, end
    elif local >= start:  # over midnight, evening part
        active, until = True, end + timedelta(days=1)
    else:  # over midnight, morning part
        active, until = local < end, end
    return {"active": active, "until": until.isoformat() if active else None}


__all__ = ["DEFAULT", "QuietHoursError", "normalize", "quiet_state"]
