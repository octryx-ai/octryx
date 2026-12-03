"""Where an invocation's callback may go: https, a host its integration allows, and past the egress rules."""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import HTTPException

from ....models import WorkspaceIntegration
from ...outbound_egress import CONNECTION_OUTBOUND_WEBHOOK, connection_rule
from ...outbound_egress.target_check import check_connection_target
from ...outbound_url_policy import REASON_UNRESOLVABLE_HOST, OutboundURLPolicyError


def _refused(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"state": "needs_configuration", "code": code, "message": message})


async def checked_callback_url(integration: WorkspaceIntegration | None, url: str | None) -> str | None:
    url = str(url or "").strip()
    if not url:
        return None
    if integration is None or not integration.callback_secret_encrypted:
        raise _refused("callback_not_configured", "Callbacks need an integration with a callback secret.")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or len(url) > 1000:
        raise _refused("callback_url_invalid", "A callback URL is an https URL without credentials.")
    if parts.hostname.lower() not in {str(host).strip().lower() for host in integration.callback_hosts or []}:
        raise _refused("callback_host_not_allowed", "The integration does not allow callbacks to this host.")
    try:
        await check_connection_target(url, connection_rule(CONNECTION_OUTBOUND_WEBHOOK))
    except OutboundURLPolicyError as refused:
        if refused.reason == REASON_UNRESOLVABLE_HOST:  # checked again, pinned, when it is sent
            return url
        raise _refused("callback_egress_refused", f"The egress rules refuse this host: {refused.reason}") from None
    return url


__all__ = ["checked_callback_url"]
