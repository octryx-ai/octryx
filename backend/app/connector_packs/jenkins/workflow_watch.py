"""Jenkins events a watching run waits for: a finished build of a job."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pull_request_events import WebhookReader, payload_text, payload_value
from app.services.workflow_runs.watch_events import WatchEvent, ci_condition
from app.services.workflow_runs.watch_provider import WatchProvider

_FINISHED = frozenset({"COMPLETED", "FINALIZED"})

def _claims(payload: Any, _headers: Mapping[str, str]) -> bool:
    return isinstance(payload_value(payload, "build"), Mapping) and bool(payload_value(payload, "name"))


def _read(payload: Any, _headers: Mapping[str, str]) -> WatchEvent | None:
    from app.services.jenkins_client import result_to_status

    if payload_text(payload, "build", "phase").upper() not in _FINISHED:
        return None
    condition = ci_condition("jenkins", result_to_status(payload_value(payload, "build", "status")))
    if condition is None:
        return None
    return WatchEvent(condition, "jenkins", job=str(payload["name"]),
                      sha=payload_text(payload, "build", "scm", "commit"),
                      build_number=payload_text(payload, "build", "number"))


WATCH = WatchProvider(ci=WebhookReader(position=3, claims=_claims, read=_read))

__all__ = ["WATCH"]
