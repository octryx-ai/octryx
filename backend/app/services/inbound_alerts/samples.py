"""Sample payloads for *Send a test alert*, one set per offered source (automation V3). Invented, generic values."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..inbound_alert_sources.neutral import GENERIC
from ..inbound_alert_sources.registry import ALERT_SOURCES, RUN_EVENT_LABELS

SAMPLE_LABELS = {
    "firing_error_rate": "Firing: high error rate (sample)",
    "firing_disk": "Firing: disk almost full (sample)",
    "resolved": "Resolved alert (sample)",
}


def _samples(source_type: str) -> Mapping[str, dict[str, Any]]:
    if source_type in RUN_EVENT_LABELS:
        return GENERIC.samples
    source = ALERT_SOURCES.get(source_type)
    return source.samples if source is not None else {}


def samples_for(source_type: str) -> list[dict[str, str]]:
    return [{"key": key, "label": SAMPLE_LABELS[key]} for key in _samples(source_type)]


def sample_payload(source_type: str, key: str) -> dict[str, Any] | None:
    return _samples(source_type).get(key)


__all__ = ["sample_payload", "samples_for"]
