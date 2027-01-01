"""Sentry issue webhooks as alerts."""

from app.services.inbound_alert_sources.contract import (
    AlertSource,
    NormalizedAlert,
    ProviderAlerts,
    hash_of,
    severity_of,
    text_of,
)


def _alert(payload: dict, source_type: str) -> NormalizedAlert:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    issue = data.get("issue") if isinstance(data.get("issue"), dict) else {}
    event = data.get("event") if isinstance(data.get("event"), dict) else {}
    source = issue or event
    status = "resolved" if text_of(payload.get("action")).lower() == "resolved" else "firing"
    issue_id = text_of(issue.get("id") or event.get("issue_id"), 80)
    return NormalizedAlert(title=text_of(source.get("title") or "Sentry issue"), status=status,
                           severity=severity_of(source.get("level")),
                           fingerprint=hash_of(source_type, issue_id or source.get("title")),
                           source_type=source_type, reference=issue_id)


def _issue(action: str, issue: str, title: str, level: str) -> dict:
    return {"action": action, "data": {"issue": {"id": issue, "title": title, "level": level}}}


SOURCE = ProviderAlerts(sources=(AlertSource("sentry", "Sentry", _alert, {
    "firing_error_rate": _issue("created", "1001", "TimeoutError in sample-api", "error"),
    "firing_disk": _issue("created", "1002", "Slow query warning in sample-db", "warning"),
    "resolved": _issue("resolved", "1001", "TimeoutError in sample-api", "error"),
}, order=50),))
