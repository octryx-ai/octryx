"""The stored form of "Routing by type": which workflow follows the triage for a Work item's type."""

from __future__ import annotations

import re
from typing import Any

from app.compatibility.work import TRIAGE_WORKFLOW_KEY

CONFIG_KEY = "triage_routing"
INCIDENT_WORKFLOW_KEY = "incident-analysis"
DEFAULT_ROUTES: dict[str, str] = {
    "feature": "epic-delivery",
    "bug": "bug-fix-reproduction",
    "incident": INCIDENT_WORKFLOW_KEY,
}
MAX_ROUTES = 30
_TYPE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,179}$")


class RoutingSettingsError(ValueError):
    def __init__(self, code: str, field: str) -> None:
        super().__init__(f"{field}: {code}")
        self.code = code
        self.field = field


def normalize_routes(value: Any, field: str = f"{CONFIG_KEY}.routes") -> dict[str, str | None]:
    if not isinstance(value, dict):
        raise RoutingSettingsError("object_required", field)
    if len(value) > MAX_ROUTES:
        raise RoutingSettingsError("too_many_routes", field)
    routes: dict[str, str | None] = {}
    for raw_type, raw_key in value.items():
        kind = str(raw_type or "").strip().lower()
        if not _TYPE.match(kind):
            raise RoutingSettingsError("type_invalid", f"{field}.{raw_type}")
        if raw_key is None or (isinstance(raw_key, str) and not raw_key.strip()):
            routes[kind] = None
            continue
        if not isinstance(raw_key, str) or not _KEY.match(raw_key.strip()):
            raise RoutingSettingsError("workflow_key_invalid", f"{field}.{kind}")
        if raw_key.strip() == TRIAGE_WORKFLOW_KEY:
            raise RoutingSettingsError("route_to_triage", f"{field}.{kind}")
        routes[kind] = raw_key.strip()
    return routes


def normalize_settings(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RoutingSettingsError("object_required", CONFIG_KEY)
    unknown = sorted(str(key) for key in set(value) - {"routes"})
    if unknown:
        raise RoutingSettingsError("unknown_key", f"{CONFIG_KEY}.{unknown[0]}")
    return {"routes": normalize_routes(value.get("routes", {}))}


def normalize_config_value(value: Any) -> Any:
    return None if value is None else normalize_settings(value)


__all__ = ["CONFIG_KEY", "DEFAULT_ROUTES", "INCIDENT_WORKFLOW_KEY", "MAX_ROUTES", "TRIAGE_WORKFLOW_KEY",
           "RoutingSettingsError", "normalize_config_value", "normalize_routes", "normalize_settings"]
