"""Grafana notifications as alerts."""

from app.services.inbound_alert_sources.contract import AlertSource, ProviderAlerts
from app.services.inbound_alert_sources.grouped import GROUPED_SAMPLES, grouped_alert

SOURCE = ProviderAlerts(sources=(
    AlertSource("grafana", "Grafana", grouped_alert, GROUPED_SAMPLES, order=20, occurrences=True),
))
