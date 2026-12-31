"""The one alert shape, and what a provider package declares about the alerts and events it sends."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

SCM_SOURCE, CI_SOURCE = "scm_pull_request", "ci_build"

_SEVERITY = {
    "critical": "critical", "crit": "critical", "high": "critical", "p1": "critical", "error": "critical",
    "fatal": "critical", "page": "critical", "sev1": "critical", "emergency": "critical",
    "warning": "warning", "warn": "warning", "medium": "warning", "p2": "warning", "p3": "warning",
    "major": "warning", "minor": "warning", "sev2": "warning", "sev3": "warning", "normal": "warning",
    "info": "info", "informational": "info", "low": "info", "p4": "info", "p5": "info", "debug": "info",
    "none": "info",
}
_RESOLVED = frozenset({"resolved", "recovered", "ok", "closed", "inactive", "normal_recovery"})


@dataclass(frozen=True)
class NormalizedAlert:
    title: str
    status: str  # firing | resolved
    severity: str  # critical | warning | info | unknown
    fingerprint: str
    source_type: str
    reference: str = ""
    summary: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    # Keyword fields with defaults, so a stored alert dict without them still reads.
    starts_at: str = ""
    ends_at: str = ""
    occurrences: tuple[tuple[str, str], ...] = ()
    common_labels: dict[str, str] = field(default_factory=dict)
    annotations: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title, "status": self.status, "severity": self.severity, "fingerprint": self.fingerprint,
            "source_type": self.source_type, "reference": self.reference, "summary": self.summary,
            "labels": dict(self.labels), "starts_at": self.starts_at, "ends_at": self.ends_at,
            "occurrences": [[fingerprint, started] for fingerprint, started in self.occurrences],
            "common_labels": dict(self.common_labels), "annotations": dict(self.annotations),
        }


@dataclass(frozen=True, slots=True)
class AlertSource:
    key: str
    label: str
    normalize: Callable[[dict, str], NormalizedAlert]  # (payload, source type)
    samples: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    order: int = 1000
    #: Read through a connector poll instead of a URL.
    polled: bool = False
    #: Names each occurrence (fingerprint and start), so a repeat is recognised without a time window.
    occurrences: bool = False
    #: Sends an identical body again while the alert fires.
    resends: bool = False


@dataclass(frozen=True, slots=True)
class TargetSection:
    # A provider's section of a Workspace alert target; ``parse(raw, errors, where)`` answers it or adds an error.
    key: str
    parse: Callable[[Any, list[str], str], dict | None]
    family: str = ""  # the evidence family only this provider can answer


@dataclass(frozen=True, slots=True)
class ProviderAlerts:
    sources: tuple[AlertSource, ...] = ()
    sections: tuple[TargetSection, ...] = ()
    #: Run event source type -> the sender's name in that source's label.
    run_events: Mapping[str, str] = field(default_factory=dict)
    #: Whether a call is this provider's, by its own headers or envelope.
    sent: Callable[[Any, Mapping[str, str]], bool] | None = None
    delivery_headers: tuple[str, ...] = ()
    token_headers: tuple[str, ...] = ()
    order: int = 1000


def severity_of(value: Any) -> str:
    return _SEVERITY.get(str(value or "").strip().lower(), "unknown")


def text_of(value: Any, limit: int = 300) -> str:
    return str(value or "").strip()[:limit]


def hash_of(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:64]


def status_of(value: Any) -> str:
    return "resolved" if str(value or "").strip().lower() in _RESOLVED else "firing"


def bounded_text(value: Any, *, limit: int) -> str | None:
    return value if isinstance(value, str) and value.strip() and len(value) <= limit else None


def has_header(headers: Mapping[str, str], name: str) -> bool:
    return any(key.lower() == name and str(value or "").strip() for key, value in headers.items())


__all__ = [
    "CI_SOURCE",
    "SCM_SOURCE",
    "AlertSource",
    "NormalizedAlert",
    "ProviderAlerts",
    "TargetSection",
    "bounded_text",
    "has_header",
    "hash_of",
    "severity_of",
    "status_of",
    "text_of",
]
