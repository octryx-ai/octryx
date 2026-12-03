"""An invocation's callback: sent once it ends, signed with its integration's callback secret, retried like an
outbound webhook delivery."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkspaceIntegration
from ....models.integration import Invocation
from ....time_utils import utc_now, utc_now_aware
from ...outbound_egress import CONNECTION_OUTBOUND_WEBHOOK, EgressRefusedError, egress_transport
from ...outbound_webhook.catalog import OUTBOUND_WEBHOOK_RETRY_DELAYS_SECONDS
from ...secret import SecretHolder, reveal_held_secret
from .service import invocation_view, refresh
from .states import TERMINAL

logger = logging.getLogger(__name__)
EVENT = "invocation.finished"
PENDING, SENT, FAILED = "pending", "sent", "failed"
BATCH = 25


def signature(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), timestamp.encode("utf-8") + b"." + body,
                                hashlib.sha256).hexdigest()


def _retry_or_fail(invocation: Invocation) -> None:
    invocation.callback_attempts = int(invocation.callback_attempts or 0) + 1
    if invocation.callback_attempts > len(OUTBOUND_WEBHOOK_RETRY_DELAYS_SECONDS):
        invocation.callback_state, invocation.callback_next_at = FAILED, None
        return
    delay = OUTBOUND_WEBHOOK_RETRY_DELAYS_SECONDS[invocation.callback_attempts - 1]
    invocation.callback_next_at = utc_now() + timedelta(seconds=delay)


async def _send(db: AsyncSession, invocation: Invocation) -> None:
    integration = await db.get(WorkspaceIntegration, invocation.integration_id or "")
    host = (urlsplit(str(invocation.callback_url or "")).hostname or "").lower()
    # Checked again at send time: a removed integration, secret or host takes no more callbacks.
    if (integration is None or integration.deleted_at is not None or not integration.callback_secret_encrypted
            or host not in {str(item).strip().lower() for item in integration.callback_hosts or []}):
        invocation.callback_state, invocation.callback_next_at = FAILED, None
        return
    holder = SecretHolder("workspace_integration", integration.id, integration.project_id)
    secret = await reveal_held_secret(db, integration.callback_secret_encrypted, holder=holder,
                                      purpose="invocation.callback.sign")
    body = json.dumps({"event": EVENT, "invocation": invocation_view(invocation)}, default=str).encode("utf-8")
    timestamp = str(int(utc_now_aware().timestamp()))
    headers = {"Content-Type": "application/json", "User-Agent": "Octryx-Invocation/1.0", "X-Octryx-Event": EVENT,
               "X-Octryx-Delivery-ID": f"{invocation.id}:{invocation.callback_attempts}",
               "X-Octryx-Timestamp": timestamp, "X-Octryx-Signature": signature(secret, timestamp, body)}
    try:
        # Egress-checked and pinned; a redirect is a failed delivery, never followed.
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False,
                                     transport=egress_transport(CONNECTION_OUTBOUND_WEBHOOK)) as client:
            response = await client.post(str(invocation.callback_url), content=body, headers=headers)
    except EgressRefusedError:
        invocation.callback_state, invocation.callback_next_at = FAILED, None
        return
    except httpx.HTTPError:
        _retry_or_fail(invocation)
        return
    if 200 <= response.status_code < 300:
        invocation.callback_state, invocation.callback_next_at = SENT, None
    else:
        _retry_or_fail(invocation)


async def _each(db: AsyncSession, rows: list[Invocation], work, code: str) -> None:
    # One row at a time, committed on its own: a row that cannot be handled never holds up the others.
    for invocation_id in [row.id for row in rows]:
        invocation = await db.get(Invocation, invocation_id)
        try:
            await work(db, invocation)
            await db.commit()
        except Exception:  # noqa: BLE001 - one bad row must not stop the batch
            logger.exception(code, extra={"invocation_id": invocation_id})
            await db.rollback()
            invocation = await db.get(Invocation, invocation_id)
            invocation.callback_state, invocation.callback_next_at = FAILED, None
            await db.commit()


async def _looked_at(db: AsyncSession, invocation: Invocation) -> None:
    await refresh(db, invocation)
    invocation.updated_at = utc_now()


async def process_invocation_callbacks(db: AsyncSession) -> int:
    # Ends nobody asked about yet are noticed here, so their callback goes out without a status read.
    # Oldest look first, and each look moves a row to the back: past BATCH long-running ones, none is starved.
    open_ones = (await db.execute(select(Invocation).where(
        Invocation.callback_url.is_not(None), Invocation.status.not_in(tuple(TERMINAL)))
        .order_by(Invocation.updated_at).limit(BATCH))).scalars().all()
    await _each(db, list(open_ones), _looked_at, "invocation.callback.refresh_failed")
    due = (await db.execute(select(Invocation).where(
        Invocation.callback_state == PENDING, Invocation.callback_next_at <= utc_now())
        .order_by(Invocation.callback_next_at).limit(BATCH))).scalars().all()
    await _each(db, list(due), _send, "invocation.callback.send_failed")
    return len(due)


__all__ = ["EVENT", "process_invocation_callbacks", "signature"]
