"""Bitbucket pull request and build status webhooks: Cloud names the event in a header, Data Center in the body."""

from collections.abc import Mapping
from typing import Any

from app.services.inbound_alert_sources.contract import CI_SOURCE, SCM_SOURCE, ProviderAlerts, has_header


def _sent(payload: Any, headers: Mapping[str, str]) -> bool:
    return has_header(headers, "x-event-key") or (isinstance(payload, Mapping) and bool(payload.get("eventKey")))


SOURCE = ProviderAlerts(run_events={SCM_SOURCE: "Bitbucket", CI_SOURCE: "Bitbucket"}, sent=_sent,
                        delivery_headers=("x-request-uuid",), order=30)
