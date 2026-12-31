"""The authoring check of what starts a phased workflow (``started_by`` on its Start box)."""

from __future__ import annotations

from typing import Any

from ..workflow_run_contracts.start_trigger import (
    STARTED_BY,
    STARTED_BY_PULL_REQUEST,
    STARTED_BY_WORK_ITEM,
    start_config,
    started_by,
)


def started_by_errors(definition: dict[str, Any]) -> list[dict[str, str]]:
    value = start_config(definition).get("started_by")
    if value is None or value in STARTED_BY:
        return []
    return [{"code": "start_trigger_invalid", "node_id": "start",
             "message": f"The Start box's started_by is one of {', '.join(STARTED_BY)} (not {value!r})."}]


__all__ = ["STARTED_BY", "STARTED_BY_PULL_REQUEST", "STARTED_BY_WORK_ITEM", "started_by", "started_by_errors"]
