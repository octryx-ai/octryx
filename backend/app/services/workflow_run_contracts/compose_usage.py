"""How a Compose step's model call is booked in ``usage_events``: its owner, and the request id that names its run."""

from __future__ import annotations

from typing import Any

DISPATCH_OWNER = "workflow_run_compose"
REQUEST_ID_LENGTH = 64


def usage_request_id(run_id: str, step: str) -> str:
    # Keep the full run ID when truncating the step to fit the request column.
    return f"compose:{run_id}:{step}"[:REQUEST_ID_LENGTH]


def run_of_request(request_id: Any) -> str:
    parts = str(request_id or "").split(":")
    return parts[1] if len(parts) > 2 else ""


__all__ = ["DISPATCH_OWNER", "REQUEST_ID_LENGTH", "run_of_request", "usage_request_id"]
