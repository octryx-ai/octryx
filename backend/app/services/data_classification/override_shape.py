"""The shape of the stored Workspace overrides; whether one is stricter than the level is ``workspace_overrides``."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .policy_rules import ACCESS_NONE, ACCESS_READ, ACCESS_READ_WRITE, CONNECTOR_FAMILIES

OVERRIDES_FIELD = "overrides"
# The value that restricts, for each switch.
STRICT_SWITCHES: dict[str, bool] = {
    "seat_allowed": False,
    "requires_governed_routing": True,
    "reranker_allowed": False,
    "remote_embeddings_allowed": False,
    "device_runs_allowed": False,
    "log_masking_required": True,
}
ACCESS_ORDER = {ACCESS_NONE: 0, ACCESS_READ: 1, ACCESS_READ_WRITE: 2}
MAX_RETENTION_DAYS = 36_500

ERROR_OVERRIDES_INVALID = "classification_overrides_invalid"
ERROR_OVERRIDE_UNKNOWN = "classification_override_unknown"


class OverrideError(ValueError):
    def __init__(self, code: str, path: str, reason: str = "") -> None:
        super().__init__(f"{path}: {code}")
        self.code = code
        self.path = path
        self.reason = reason


def shape_checked(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise OverrideError(ERROR_OVERRIDES_INVALID, OVERRIDES_FIELD)
    checked: dict[str, Any] = {}
    for key, value in raw.items():
        path = f"{OVERRIDES_FIELD}.{key}"
        if key in STRICT_SWITCHES:
            if type(value) is not bool:
                raise OverrideError(ERROR_OVERRIDES_INVALID, path)
            checked[key] = value
        elif key == "connectors":
            if not isinstance(value, Mapping) or any(family not in CONNECTOR_FAMILIES or access not in ACCESS_ORDER
                                                     for family, access in value.items()):
                raise OverrideError(ERROR_OVERRIDES_INVALID, path)
            checked[key] = dict(value)
        elif key == "transcript_retention_days":
            if type(value) is not int or not 1 <= value <= MAX_RETENTION_DAYS:
                raise OverrideError(ERROR_OVERRIDES_INVALID, path)
            checked[key] = value
        else:
            raise OverrideError(ERROR_OVERRIDE_UNKNOWN, path)
    return checked


__all__ = [
    "ACCESS_ORDER",
    "OVERRIDES_FIELD",
    "STRICT_SWITCHES",
    "OverrideError",
    "shape_checked",
]
