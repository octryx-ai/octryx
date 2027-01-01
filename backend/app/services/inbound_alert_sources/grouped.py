"""The group notification several providers send: a list of labelled alerts with their common labels."""

from __future__ import annotations

import json
from typing import Any

from ..inbound_alert_contracts import MAX_OCCURRENCES, iso_instant, parse_instant
from .contract import NormalizedAlert, hash_of, severity_of, status_of, text_of

_RANK = {"critical": 3, "warning": 2, "unknown": 1, "info": 0}
MAX_LABELS = 40
MAX_LABEL_VALUE = 120
MAX_ANNOTATIONS = 20
MAX_ANNOTATION_VALUE = 500


def _exact(value: Any, limit: int) -> str:
    # Not stripped and never cut to a shorter equal value: target mapping matches these exactly, so a value over the
    # limit ends in an ellipsis that no configured value of at most ``limit`` characters can equal.
    text = value if isinstance(value, str) else json.dumps(value, default=str) if value is not None else ""
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def _bounded_map(raw: Any, *, keys: int, limit: int) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    items = sorted((str(key), value) for key, value in raw.items())[:keys]
    return {_exact(key, MAX_LABEL_VALUE): _exact(value, limit) for key, value in items}


def grouped_alert(payload: dict, source_type: str) -> NormalizedAlert:
    alerts = [item for item in payload.get("alerts") or [] if isinstance(item, dict)]
    firing = [item for item in alerts if status_of(item.get("status") or payload.get("status")) == "firing"]
    shown = firing or alerts
    first = shown[0] if shown else {}
    labels = {str(k): text_of(v, 120) for k, v in (first.get("labels") or {}).items()} if first else {}
    name = labels.get("alertname") or text_of(payload.get("title")) or "Alert"
    target = labels.get("service") or labels.get("job") or labels.get("instance") or ""
    title = f"{name} · {target}" if target else name
    if len(shown) > 1:
        title = f"{title} (+{len(shown) - 1} more)"
    severity = max((severity_of((item.get("labels") or {}).get("severity")) for item in shown),
                   key=lambda value: _RANK[value], default="unknown")
    fingerprints = sorted(str(item.get("fingerprint") or hash_of(item.get("labels") or {})) for item in shown)
    summary = text_of(((first.get("annotations") or {}) if first else {}).get("summary"), 500)
    status = "firing" if firing else status_of(payload.get("status") or (first.get("status") if first else ""))
    started = [instant for instant in (parse_instant(item.get("startsAt")) for item in shown) if instant]
    ended = [instant for instant in (parse_instant(item.get("endsAt")) for item in shown) if instant]
    occurrences = sorted({
        (str(item.get("fingerprint") or hash_of(item.get("labels") or {}))[:64],
         iso_instant(instant) if (instant := parse_instant(item.get("startsAt"))) else "")
        for item in shown
    })[:MAX_OCCURRENCES]
    common = payload.get("commonLabels")
    common_labels = _bounded_map(common if isinstance(common, dict) and common else (first.get("labels") or {})
                                 if first else {}, keys=MAX_LABELS, limit=MAX_LABEL_VALUE)
    shared = payload.get("commonAnnotations")
    annotations = _bounded_map(shared if isinstance(shared, dict) and shared else (first.get("annotations") or {})
                               if first else {}, keys=MAX_ANNOTATIONS, limit=MAX_ANNOTATION_VALUE)
    return NormalizedAlert(title=text_of(title), status=status, severity=severity,
                           fingerprint=hash_of(source_type, fingerprints), source_type=source_type, summary=summary,
                           labels=labels, starts_at=iso_instant(min(started)) if started else "",
                           ends_at=iso_instant(max(ended)) if status == "resolved" and ended else "",
                           occurrences=tuple(occurrences), common_labels=common_labels, annotations=annotations)


def _sample(status: str, name: str, severity: str, service: str, summary: str) -> dict[str, Any]:
    return {
        "status": status,
        "alerts": [{
            "status": status,
            "labels": {"alertname": name, "severity": severity, "service": service},
            "annotations": {"summary": summary},
            "startsAt": "2026-01-01T10:00:00Z",
            "fingerprint": f"sample-{name.lower()}",
        }],
    }


GROUPED_SAMPLES: dict[str, dict[str, Any]] = {
    "firing_error_rate": _sample("firing", "HighErrorRate", "critical", "sample-api",
                                 "Error rate above 5% for 10 minutes"),
    "firing_disk": _sample("firing", "DiskAlmostFull", "warning", "sample-db", "Disk 92% full"),
    "resolved": _sample("resolved", "HighErrorRate", "critical", "sample-api", "Error rate back to normal"),
}

__all__ = ["GROUPED_SAMPLES", "grouped_alert"]
