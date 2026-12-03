"""Whether the platform's LiteLLM answers: one state per process, shown on the health endpoint, in Admin › Models and
as the chat's banner, and read by the gateway before it retries."""

from __future__ import annotations

from .probe import GatewayHealthProbe, bundled_origin
from .state import STATE_DEGRADED, STATE_DOWN, STATE_UNKNOWN, STATE_UP, is_down, origin_of, snapshot, state_of

_CHECK_STATUS = {STATE_UP: "ok", STATE_DEGRADED: "degraded", STATE_DOWN: "error", STATE_UNKNOWN: "unknown"}


def bundled_snapshot() -> dict[str, object] | None:
    origin = bundled_origin()
    return snapshot(origin) if origin else None


def bundled_down() -> bool:
    origin = bundled_origin()
    return bool(origin) and is_down(origin)


def health_check() -> dict[str, object] | None:
    # A component of ``/api/v1/health``, not a critical one: the platform runs without LiteLLM, its turns do not.
    seen = bundled_snapshot()
    if seen is None:
        return None
    failure = seen["last_failure"] if isinstance(seen["last_failure"], dict) else {}
    return {"status": _CHECK_STATUS[str(seen["state"])], "response_time_ms": 0,
            "error": str(failure.get("reason") or "") if seen["state"] == STATE_DOWN else None,
            "state": seen["state"], "down_since": seen["down_since"], "last_success_at": seen["last_success_at"]}


__all__ = [
    "STATE_DEGRADED",
    "STATE_DOWN",
    "STATE_UNKNOWN",
    "STATE_UP",
    "GatewayHealthProbe",
    "bundled_down",
    "bundled_origin",
    "bundled_snapshot",
    "health_check",
    "is_down",
    "origin_of",
    "snapshot",
    "state_of",
]
