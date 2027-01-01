"""The JSON of one sidebar thread row, with its sub-threads."""

from __future__ import annotations

from typing import Any

from ...time_utils import utc_isoformat

__all__ = ["serialize_thread_row"]


# Device runs: the owner's own device name only, with the engine of the newest job, the profile (seat / governed) and
# the model for the phone's run line.
def _execution_target(target: dict[str, Any] | None) -> dict[str, Any] | None:
    if not target:
        return None
    payload = {
        "kind": "device",
        "deviceName": target["device_name"],
        "engine": target.get("engine"),
        "profile": target.get("profile"),
        "model": target.get("model"),
    }
    if target.get("model_requested"):
        payload["modelRequested"] = target["model_requested"]
    return payload


def serialize_thread_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "threadNumber": int(row.get("thread_number") or 0),
        "title": row["title"],
        "preview": row["preview"],
        "messageCount": row["message_count"],
        "approvalCount": int(row.get("approval_count") or 0),
        "pendingApprovalCount": int(row.get("pending_approval_count") or 0),
        "projectName": row["project_name"],
        "runtimeLabel": row["runtime_label"],
        "startedAt": utc_isoformat(row["started_at"]),
        "lastActivityAt": utc_isoformat(row.get("last_activity_at") or row["started_at"]),
        "executionTarget": _execution_target(row.get("execution_target")),
        "isSelected": row["is_selected"],
        "status": row["status"],
        "runStatus": row.get("run_status") or "",
        "runCompletionReason": row.get("run_completion_reason") or "",
        "stopReason": row.get("stop_reason"),
        # The newest turn trace recorded an explicit runtime stop (False when unknown).
        "latestTurnStopped": bool(row.get("latest_turn_stopped")),
        # The closed runtime stop reason of that stop (``RUNTIME_STOP_REASONS``), else null; never content.
        "latestTurnStopReason": row.get("latest_turn_stop_reason") or None,
        "isPinned": bool(row.get("is_pinned")),
        "parentSessionId": row.get("parent_session_id") or None,
        "isSubThread": bool(row.get("parent_session_id")),
        "subThreadCount": int(row.get("sub_thread_count") or 0),
        "subThreads": [serialize_thread_row(child) for child in row.get("sub_threads") or []],
    }
