"""Whether an installed provider still stands behind a webhook call. A stored webhook outlives the provider package:
its record stays, and its calls are recorded but neither read nor routed."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models.integration.webhook import Webhook
from ..inbound_alert_format import SOURCE_TYPES
from ..inbound_alert_sources.contract import CI_SOURCE
from ..inbound_alert_sources.registry import PROVIDER_ALERTS
from ..webhook_start_limit import OUTCOME_NEEDS_SETUP
from .admission import SETUP_MESSAGES, SETUP_SOURCE_UNAVAILABLE
from .alert_events import _event


def source_offered(webhook: Webhook) -> bool:
    return (webhook.source_type or "generic") in SOURCE_TYPES


def _read_provider(source_type: str, payload: Any, headers: Mapping[str, str]) -> str:
    from ..pull_request_events import pull_request_event
    from ..workflow_runs.watch_events import ci_event, scm_event

    event = (ci_event(payload, headers) if source_type == CI_SOURCE
             else scm_event(payload, headers) or pull_request_event(payload, headers))
    return event.provider if event is not None else ""


def sent_by_installed_provider(source_type: str, payload: Any, headers: Mapping[str, str]) -> bool:
    senders = {key for key, alerts in PROVIDER_ALERTS.items()
               if source_type in alerts.run_events and alerts.sent is not None and alerts.sent(payload, headers)}
    # The reader must agree with the claim, so a mixed envelope never reaches an absent provider's path.
    return bool(senders) and _read_provider(source_type, payload, headers) in {"", *senders}


async def record_unavailable_source(db: AsyncSession, webhook: Webhook, data: Any, *, is_test: bool,
                                    signature_method: str | None) -> dict[str, Any]:
    words = SETUP_MESSAGES[SETUP_SOURCE_UNAVAILABLE]
    event = _event(webhook, outcome=OUTCOME_NEEDS_SETUP, alert=None, payload=data, is_test=is_test, words=words)
    db.add(event)
    await db.commit()
    return {"accepted": False, "event_id": event.id, "outcome": OUTCOME_NEEDS_SETUP,
            "reason": SETUP_SOURCE_UNAVAILABLE, "message": words, "task_run_id": None, "signature": signature_method}


__all__ = ["record_unavailable_source", "sent_by_installed_provider", "source_offered"]
