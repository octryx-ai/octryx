"""GitLab merge request and pipeline webhooks. ``X-Gitlab-Token`` carries the webhook's shared secret."""

from collections.abc import Mapping
from typing import Any

from app.services.inbound_alert_sources.contract import CI_SOURCE, SCM_SOURCE, ProviderAlerts, has_header


def _sent(payload: Any, headers: Mapping[str, str]) -> bool:
    return has_header(headers, "x-gitlab-event") or (isinstance(payload, Mapping) and bool(payload.get("object_kind")))


SOURCE = ProviderAlerts(run_events={SCM_SOURCE: "GitLab", CI_SOURCE: "GitLab"}, sent=_sent,
                        delivery_headers=("x-gitlab-event-uuid",), token_headers=("x-gitlab-token",), order=20)
