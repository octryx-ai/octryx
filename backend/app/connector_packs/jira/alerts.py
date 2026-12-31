"""Polled Jira changes as alerts."""

from app.services.inbound_alert_sources.contract import AlertSource, ProviderAlerts
from app.services.inbound_alert_sources.neutral import change_alert

SOURCE = ProviderAlerts(sources=(AlertSource("jira_change", "Jira change", change_alert, {
    "firing_error_rate": {"key": "SAMPLE-1", "summary": "Checkout fails for some users", "priority": "Highest",
                          "status": "Open", "updated": "2026-01-01T10:00:00Z"},
}, order=70, polled=True),))
