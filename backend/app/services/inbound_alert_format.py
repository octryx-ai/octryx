"""One shape for an incoming alert, whatever sent it. Only sources of installed providers are known here."""

from __future__ import annotations

from typing import Any

from .inbound_alert_contracts import MAX_OCCURRENCES, iso_instant, parse_instant
from .inbound_alert_sources.contract import CI_SOURCE, SCM_SOURCE, NormalizedAlert, severity_of, text_of
from .inbound_alert_sources.registry import ALERT_SOURCES, RUN_EVENT_LABELS

SOURCE_LABELS = {**{key: source.label for key, source in ALERT_SOURCES.items()}, **RUN_EVENT_LABELS}
SOURCE_TYPES = tuple(SOURCE_LABELS)
# Sources that move waiting workflow runs instead of starting an Action.
RUN_EVENT_SOURCE_TYPES = frozenset({SCM_SOURCE, CI_SOURCE})
# Sources that arrive through a connector poll instead of a URL.
POLLED_SOURCE_TYPES = frozenset(key for key, source in ALERT_SOURCES.items() if source.polled)


def normalize_alert(source_type: str, payload: Any) -> NormalizedAlert:
    source = ALERT_SOURCES.get(source_type)
    if source is None:
        raise ValueError("The alert source is not installed")
    body = payload if isinstance(payload, dict) else {"message": text_of(payload, 500)}
    return source.normalize(body, source_type)


__all__ = [
    "MAX_OCCURRENCES",
    "POLLED_SOURCE_TYPES",
    "RUN_EVENT_SOURCE_TYPES",
    "SOURCE_LABELS",
    "SOURCE_TYPES",
    "NormalizedAlert",
    "iso_instant",
    "normalize_alert",
    "parse_instant",
    "severity_of",
]
