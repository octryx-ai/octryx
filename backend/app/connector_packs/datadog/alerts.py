"""Datadog monitor webhooks as alerts."""

from app.services.inbound_alert_sources.contract import (
    AlertSource,
    NormalizedAlert,
    ProviderAlerts,
    hash_of,
    severity_of,
    status_of,
    text_of,
)


def _alert(payload: dict, source_type: str) -> NormalizedAlert:
    transition = text_of(payload.get("alert_transition") or payload.get("transition")).lower()
    status = "resolved" if transition in {"recovered", "resolved"} else status_of(payload.get("status"))
    title = text_of(payload.get("title") or payload.get("event_title") or "Datadog alert")
    severity = severity_of(payload.get("priority") or payload.get("alert_priority") or payload.get("alert_type"))
    key = payload.get("alert_id") or payload.get("aggregate") or title
    return NormalizedAlert(title=title, status=status, severity=severity, fingerprint=hash_of(source_type, key),
                           source_type=source_type, reference=text_of(payload.get("id"), 80),
                           summary=text_of(payload.get("body") or payload.get("text"), 500))


SOURCE = ProviderAlerts(sources=(AlertSource("datadog", "Datadog", _alert, {
    "firing_error_rate": {"title": "High error rate on sample-api", "alert_transition": "Triggered",
                          "priority": "P1", "alert_id": "sample-1", "body": "Error rate above 5%"},
    "firing_disk": {"title": "Disk almost full on sample-db", "alert_transition": "Triggered",
                    "priority": "P2", "alert_id": "sample-2", "body": "Disk 92% full"},
    "resolved": {"title": "High error rate on sample-api", "alert_transition": "Recovered",
                 "priority": "P1", "alert_id": "sample-1"},
}, order=30),))
