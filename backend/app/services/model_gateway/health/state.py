"""How this process last found each LiteLLM it calls, keyed by origin: fed by every upstream call and by the probe of
the bundled LiteLLM. Kept in process only: every API process calls LiteLLM and probes it itself."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from ....time_utils import utc_isoformat, utc_now

STATE_UP = "up"
STATE_DEGRADED = "degraded"
STATE_DOWN = "down"
STATE_UNKNOWN = "unknown"

# Three calls in a row that never reached LiteLLM: one is a blip the retry absorbs, three are an outage.
DOWN_AFTER_TRANSPORT_FAILURES = 3
# A provider behind LiteLLM that answered 429/5xx keeps the gateway degraded this long.
DEGRADED_SECONDS = 300

REASON_PROBE_UNREACHABLE = "probe_unreachable"


@dataclass(slots=True)
class _Health:
    down_since: datetime | None = None
    transport_failures: int = 0
    last_success_at: datetime | None = None
    last_probe_ok_at: datetime | None = None
    last_provider_error_at: datetime | None = None
    last_failure: dict[str, object] | None = None


_by_origin: dict[str, _Health] = {}


def origin_of(url: str) -> str:
    parsed = httpx.URL(url)
    return f"{parsed.scheme}://{parsed.host}" + (f":{parsed.port}" if parsed.port else "")


def _health(origin: str) -> _Health:
    return _by_origin.setdefault(origin, _Health())


def _failure(state: str, reason: str, status: int | None) -> dict[str, object]:
    # Fixed codes only: never an upstream body or exception text.
    return {"state": state, "reason": reason, "http_status": status, "at": utc_isoformat(utc_now())}


def record_success(origin: str) -> None:
    health = _health(origin)
    health.last_success_at, health.transport_failures, health.down_since = utc_now(), 0, None


def record_transport_failure(origin: str, state: str, reason: str) -> None:
    health = _health(origin)
    health.transport_failures += 1
    health.last_failure = _failure(state, reason, None)
    if health.transport_failures >= DOWN_AFTER_TRANSPORT_FAILURES and health.down_since is None:
        health.down_since = utc_now()


def record_provider_error(origin: str, state: str, reason: str, status: int) -> None:
    # LiteLLM answered, so it is up; the provider behind it is not.
    health = _health(origin)
    health.transport_failures, health.down_since = 0, None
    health.last_provider_error_at = utc_now()
    health.last_failure = _failure(state, reason, status)


def record_probe(origin: str, *, ok: bool, state: str = "", reason: str = "") -> None:
    health = _health(origin)
    if ok:
        health.last_probe_ok_at, health.transport_failures, health.down_since = utc_now(), 0, None
        return
    # The probe asks LiteLLM itself whether it lives: one failed answer is enough.
    health.last_failure = _failure(state, reason or REASON_PROBE_UNREACHABLE, None)
    if health.down_since is None:
        health.down_since = utc_now()


def state_of(origin: str) -> str:
    health = _by_origin.get(origin)
    if health is None:
        return STATE_UNKNOWN
    if health.down_since is not None:
        return STATE_DOWN
    recent = utc_now() - timedelta(seconds=DEGRADED_SECONDS)
    if health.last_provider_error_at is not None and health.last_provider_error_at > recent:
        return STATE_DEGRADED
    if health.last_success_at is None and health.last_probe_ok_at is None:
        return STATE_UNKNOWN
    return STATE_UP


def is_down(origin: str) -> bool:
    return state_of(origin) == STATE_DOWN


def down_for(origin: str) -> float:
    health = _by_origin.get(origin)
    if health is None or health.down_since is None:
        return 0.0
    return (utc_now() - health.down_since).total_seconds()


def snapshot(origin: str) -> dict[str, object]:
    health = _by_origin.get(origin) or _Health()
    return {
        "state": state_of(origin),
        "down_since": utc_isoformat(health.down_since),
        "last_success_at": utc_isoformat(health.last_success_at),
        "last_probe_ok_at": utc_isoformat(health.last_probe_ok_at),
        "last_failure": dict(health.last_failure) if health.last_failure else None,
    }


def forget_all() -> None:
    _by_origin.clear()


__all__ = [
    "DEGRADED_SECONDS",
    "DOWN_AFTER_TRANSPORT_FAILURES",
    "STATE_DEGRADED",
    "STATE_DOWN",
    "STATE_UNKNOWN",
    "STATE_UP",
    "down_for",
    "forget_all",
    "is_down",
    "origin_of",
    "record_probe",
    "record_provider_error",
    "record_success",
    "record_transport_failure",
    "snapshot",
    "state_of",
]
