"""Polled ServiceNow changes as alerts, and the configuration item an alert target names."""

from typing import Any

from app.services.inbound_alert_sources.contract import AlertSource, ProviderAlerts, TargetSection, bounded_text
from app.services.inbound_alert_sources.neutral import change_alert


def _section(raw: Any, errors: list[str], where: str) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - {"cmdb_ci"}:
        errors.append(f"{where}: servicenow takes cmdb_ci")
        return None
    item = raw.get("cmdb_ci")
    if item is not None and bounded_text(item, limit=200) is None:
        errors.append(f"{where}: servicenow.cmdb_ci must be a name or null")
        return None
    return {"cmdb_ci": item}


SOURCE = ProviderAlerts(
    sources=(AlertSource("servicenow_change", "ServiceNow change", change_alert, {
        "firing_error_rate": {"number": "INC0000001", "short_description": "Checkout fails for some users",
                              "priority": "1", "state": "New", "sys_updated_on": "2026-01-01 10:00:00"},
    }, order=70, polled=True),),
    sections=(TargetSection("servicenow", _section),),
)
