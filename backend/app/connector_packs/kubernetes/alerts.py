"""The namespace and cluster connection an alert target names."""

import re
from typing import Any

from app.services.inbound_alert_sources.contract import ProviderAlerts, TargetSection, bounded_text

_NAMESPACE = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")


def _section(raw: Any, errors: list[str], where: str) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - {"namespace", "connection_id"}:
        errors.append(f"{where}: kubernetes takes namespace and connection_id")
        return None
    namespace = raw.get("namespace")
    if not isinstance(namespace, str) or not _NAMESPACE.match(namespace):
        errors.append(f"{where}: kubernetes.namespace must be one Kubernetes namespace name")
        return None
    connection = raw.get("connection_id")
    if connection is not None and bounded_text(connection, limit=64) is None:
        errors.append(f"{where}: kubernetes.connection_id must be an id or null")
        return None
    return {"namespace": namespace, "connection_id": connection}


SOURCE = ProviderAlerts(sections=(TargetSection("kubernetes", _section, family="kubernetes"),))
