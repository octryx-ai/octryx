"""The inbound alert an Action run carries as its input."""

from __future__ import annotations

from typing import Any

INBOUND_ALERT_KEY = "inbound_alert"


def inbound_alert_of(task_run: Any) -> dict[str, Any] | None:
    # A retry and the turn re-driven after a continued workflow run carry the same alert.
    if getattr(task_run, "trigger_type", None) not in ("webhook", "retry", "workflow_continue"):
        return None
    payload = task_run.input_ if isinstance(task_run.input_, dict) else {}
    alert = payload.get(INBOUND_ALERT_KEY)
    return alert if isinstance(alert, dict) else None


__all__ = ["INBOUND_ALERT_KEY", "inbound_alert_of"]
