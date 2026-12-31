"""The stored shape of a person's quiet hours (``NotificationPreference.quiet_hours``) and its validation."""

from __future__ import annotations

import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT = {"enabled": False, "start": "19:00", "end": "08:00", "timezone": "Europe/Zurich"}
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class QuietHoursError(ValueError):
    pass


def normalize(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise QuietHoursError("quiet_hours is an object")
    merged = {**DEFAULT, **{key: value[key] for key in DEFAULT if key in value}}
    if type(merged["enabled"]) is not bool:
        raise QuietHoursError("quiet_hours.enabled is true or false")
    for key in ("start", "end"):
        if not isinstance(merged[key], str) or not _HHMM.match(merged[key]):
            raise QuietHoursError(f"quiet_hours.{key} is HH:MM")
    try:
        ZoneInfo(str(merged["timezone"]))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise QuietHoursError("quiet_hours.timezone is an IANA time zone") from exc
    return merged


__all__ = ["DEFAULT", "QuietHoursError", "normalize"]
