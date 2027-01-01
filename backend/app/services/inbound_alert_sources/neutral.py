"""The formats no provider owns: any JSON, and one changed record of a polled tracker."""

from __future__ import annotations

from .contract import AlertSource, NormalizedAlert, hash_of, severity_of, status_of, text_of


def change_alert(payload: dict, source_type: str) -> NormalizedAlert:
    key = text_of(payload.get("key") or payload.get("number") or payload.get("id"), 80)
    title = text_of(payload.get("summary") or payload.get("short_description") or key or "Change")
    updated = text_of(payload.get("updated") or payload.get("sys_updated_on"), 40)
    return NormalizedAlert(title=f"{key} · {title}" if key and key not in title else title,
                           status=status_of(payload.get("status") or payload.get("state")),
                           severity=severity_of(payload.get("priority") or payload.get("severity")),
                           fingerprint=hash_of(source_type, key, updated), source_type=source_type, reference=key)


def generic_alert(payload: dict, source_type: str) -> NormalizedAlert:
    title = text_of(payload.get("title") or payload.get("name") or payload.get("summary") or payload.get("message")
                    or "Incoming event")
    key = payload.get("fingerprint") or payload.get("id") or payload.get("alert_id") or title
    return NormalizedAlert(title=title, status=status_of(payload.get("status") or payload.get("state")),
                           severity=severity_of(payload.get("severity") or payload.get("priority")),
                           fingerprint=hash_of(source_type, key), source_type=source_type,
                           summary=text_of(payload.get("description") or payload.get("details"), 500))


GENERIC = AlertSource("generic", "Any JSON", generic_alert, {
    "firing_error_rate": {"title": "High error rate on sample-api", "severity": "critical", "status": "firing",
                          "fingerprint": "sample-1"},
    "firing_disk": {"title": "Disk almost full on sample-db", "severity": "warning", "status": "firing",
                    "fingerprint": "sample-2"},
    "resolved": {"title": "High error rate on sample-api", "severity": "critical", "status": "resolved",
                 "fingerprint": "sample-1"},
}, order=60)

__all__ = ["GENERIC", "change_alert"]
