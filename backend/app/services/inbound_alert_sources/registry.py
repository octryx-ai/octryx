"""The alert sources this installation offers: the neutral ones and those of the installed providers."""

from __future__ import annotations

from app.connector_registry import provider_modules, providers

from ..provider_contributions import contributions
from .contract import CI_SOURCE, SCM_SOURCE, AlertSource, ProviderAlerts, TargetSection
from .neutral import GENERIC, change_alert

_POLLED_ORDER = 70
_RUN_EVENT_LABELS = {SCM_SOURCE: "Pull request", CI_SOURCE: "CI build"}


def _provider_alerts() -> dict[str, ProviderAlerts]:
    found = contributions("app.services.inbound_alert_sources", "source")
    for key, module in provider_modules(point="events.alert").items():
        if key in found:
            raise ValueError(f"Duplicate alert contribution for {key}")
        found[key] = module.SOURCE
    return dict(sorted(found.items(), key=lambda item: item[1].order))


def _sources() -> dict[str, AlertSource]:
    rows = {GENERIC.key: GENERIC}
    for spec in providers().values():
        if spec.poll:
            key, label, _reader = spec.poll
            rows[key] = AlertSource(key, label, change_alert, order=_POLLED_ORDER, polled=True)
    declared = [source for alerts in PROVIDER_ALERTS.values() for source in alerts.sources]
    for source in declared:
        if source.key in rows and not (source.polled and rows[source.key].polled):
            raise ValueError(f"Duplicate alert source {source.key}")
        rows[source.key] = source
    return {source.key: source for source in sorted(rows.values(), key=lambda source: source.order)}


def _run_event_labels() -> dict[str, str]:
    labels = {}
    for source_type, label in _RUN_EVENT_LABELS.items():
        senders = [alerts.run_events[source_type] for alerts in PROVIDER_ALERTS.values()
                   if source_type in alerts.run_events]
        if senders:
            labels[source_type] = f"{label} ({', '.join(senders)})"
    return labels


def _sections() -> dict[str, TargetSection]:
    sections = {}
    for alerts in PROVIDER_ALERTS.values():
        for section in alerts.sections:
            if section.key in sections:
                raise ValueError(f"Duplicate alert target section {section.key}")
            sections[section.key] = section
    return sections


PROVIDER_ALERTS = _provider_alerts()
ALERT_SOURCES = _sources()
RUN_EVENT_LABELS = _run_event_labels()
TARGET_SECTIONS = _sections()

__all__ = ["ALERT_SOURCES", "PROVIDER_ALERTS", "RUN_EVENT_LABELS", "TARGET_SECTIONS"]
