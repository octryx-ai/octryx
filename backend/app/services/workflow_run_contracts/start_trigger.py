"""What starts a phased workflow, as its definition says it (flow rules belong in the workflow definition, never in a
list of keys in the code)."""

from __future__ import annotations

from typing import Any

STARTED_BY_WORK_ITEM, STARTED_BY_PULL_REQUEST = "work_item", "pull_request"
STARTED_BY = (STARTED_BY_WORK_ITEM, STARTED_BY_PULL_REQUEST)


def start_config(definition: dict[str, Any]) -> dict[str, Any]:
    for node in definition.get("nodes") or []:
        if isinstance(node, dict) and node.get("type") == "start":
            return dict(node.get("config") or {}) if isinstance(node.get("config"), dict) else {}
    return {}


def started_by(definition: dict[str, Any]) -> str:
    value = str(start_config(definition).get("started_by") or STARTED_BY_WORK_ITEM)
    return value if value in STARTED_BY else STARTED_BY_WORK_ITEM


__all__ = ["STARTED_BY", "STARTED_BY_PULL_REQUEST", "STARTED_BY_WORK_ITEM", "start_config", "started_by"]
