"""GitHub pull request and Actions webhooks."""

from collections.abc import Mapping
from typing import Any

from app.services.inbound_alert_sources.contract import CI_SOURCE, SCM_SOURCE, ProviderAlerts, has_header


def _sent(payload: Any, headers: Mapping[str, str]) -> bool:
    return has_header(headers, "x-github-event")


SOURCE = ProviderAlerts(run_events={SCM_SOURCE: "GitHub", CI_SOURCE: "GitHub Actions"}, sent=_sent,
                        delivery_headers=("x-github-delivery",), order=10)
