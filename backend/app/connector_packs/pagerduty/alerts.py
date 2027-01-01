"""PagerDuty incident webhooks as alerts."""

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
    event = payload.get("event") if isinstance(payload.get("event"), dict) else payload
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    event_type = text_of(event.get("event_type")).lower()
    status = "resolved" if event_type.endswith(".resolved") else status_of(data.get("status"))
    priority = data.get("priority") if isinstance(data.get("priority"), dict) else {}
    severity = severity_of(priority.get("summary") or data.get("urgency"))
    incident = text_of(data.get("id"), 80)
    return NormalizedAlert(title=text_of(data.get("title") or "PagerDuty incident"), status=status,
                           severity=severity, fingerprint=hash_of(source_type, incident or data.get("title")),
                           source_type=source_type, reference=incident)


def _incident(event_type: str, incident: str, title: str, urgency: str) -> dict:
    return {"event": {"event_type": event_type, "data": {"id": incident, "title": title, "urgency": urgency}}}


SOURCE = ProviderAlerts(sources=(AlertSource("pagerduty", "PagerDuty", _alert, {
    "firing_error_rate": _incident("incident.triggered", "SAMPLE1", "High error rate on sample-api", "high"),
    "firing_disk": _incident("incident.triggered", "SAMPLE2", "Disk almost full on sample-db", "low"),
    "resolved": _incident("incident.resolved", "SAMPLE1", "High error rate on sample-api", "high"),
}, order=40),))
