"""The gateway's last refusal of a session's model call, kept for the device turn that made it: a coding engine
reports a refused call only as a failed connection, so the turn shows the gateway's reason instead."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...gateway_contract.agent import (
    HEADER_GATEWAY_REASON,
    HEADER_GATEWAY_STATE,
    STATE_DENIED,
    STATE_NEEDS_CONFIGURATION,
)
from ...gateway_contract.errors import (
    GATEWAY_STATE_CONFIGURATION_INVALID,
    GATEWAY_STATE_RATE_LIMITED,
    GATEWAY_STATE_TIMEOUT,
    GATEWAY_STATE_UNAUTHORIZED,
    GATEWAY_STATE_UNAVAILABLE,
    GATEWAY_STATE_UNREACHABLE,
)
from ...gateway_contract.refusals import REASON_COUNT_TOKENS_UNSUPPORTED
from ...policy_evaluation.schema import ROUTE_GOVERNED

logger = logging.getLogger(__name__)

MAX_REASON = 80
LOCK_TIMEOUT_MS = 2000
NOTED_STATES = (STATE_DENIED, STATE_NEEDS_CONFIGURATION)
# What the engine recovers from by itself (an upstream error it retries, a token count it does without) never names
# the turn: only the gateway's own policy and configuration refusals do.
UNNOTED_REASON = REASON_COUNT_TOKENS_UNSUPPORTED
UNNOTED_PREFIX = "upstream_"
# A device code that says only that the engine's model call failed: the gateway's reason replaces it.
GENERIC_ENGINE_ERRORS = frozenset({"", "codex_error_httpConnectionFailed",
                                   "codex_error_responseStreamConnectionFailed"})


# A turn the engine gave up on after the gateway could not serve its calls: the turn says which of the two it was.
REASON_MODEL_GATEWAY_UNAVAILABLE = "model_gateway_unavailable"
REASON_MODEL_GATEWAY_NEEDS_CONFIGURATION = "model_gateway_needs_configuration"
# LiteLLM did not serve the call (down, silent, busy): a later turn may pass.
OUTAGE_STATES = frozenset({GATEWAY_STATE_UNREACHABLE, GATEWAY_STATE_TIMEOUT, GATEWAY_STATE_UNAVAILABLE,
                           GATEWAY_STATE_RATE_LIMITED})
# LiteLLM refused the platform's own credential, or its endpoint redirects: an administrator fixes it.
GATEWAY_CONFIGURATION_STATES = frozenset({GATEWAY_STATE_UNAUTHORIZED, GATEWAY_STATE_CONFIGURATION_INVALID})
# The most specific refusal of a turn names it: a policy refusal outranks the gateway's configuration, which
# outranks an outage the engine may have retried past.
RANK_POLICY, RANK_CONFIGURATION, RANK_OUTAGE = 3, 2, 1


def _noted(state: str, reason: str) -> bool:
    return bool(reason) and state in NOTED_STATES and reason != UNNOTED_REASON and not reason.startswith(UNNOTED_PREFIX)


def turn_reason(state: str, reason: str, *, route: str = ROUTE_GOVERNED) -> tuple[str, int]:
    if _noted(state, reason):
        return reason, RANK_POLICY
    if route != ROUTE_GOVERNED:
        return "", 0  # a seat relay calls the provider itself: its failure is not LiteLLM's
    if state in GATEWAY_CONFIGURATION_STATES:
        return REASON_MODEL_GATEWAY_NEEDS_CONFIGURATION, RANK_CONFIGURATION
    if state in OUTAGE_STATES:
        return REASON_MODEL_GATEWAY_UNAVAILABLE, RANK_OUTAGE
    return "", 0


async def note_refusal(session_id: str, response: Any, *, route: str = "") -> None:
    headers = getattr(response, "headers", None)
    reason = str(headers.get(HEADER_GATEWAY_REASON) or "") if headers is not None else ""
    state = str(headers.get(HEADER_GATEWAY_STATE) or "") if headers is not None else ""
    named = turn_reason(state, reason, route=route)
    if not session_id or int(getattr(response, "status_code", 200) or 200) < 400 or not named[0]:
        return
    from .... import db as db_core

    try:
        # Its own session: a failed note never touches what the request itself writes.
        async with db_core.async_session_factory() as db:
            await _write_note(db, session_id, reason, state, named)
    except Exception:  # noqa: BLE001 - the refusal itself was already answered; the note is information only
        logger.warning("gateway.refusal_note_failed", exc_info=True)


async def _write_note(db: AsyncSession, session_id: str, reason: str, state: str, named: tuple[str, int]) -> None:
    from ....models import DeviceJob, Session
    from ....time_utils import utc_now

    if db.get_bind().dialect.name == "postgresql":
        # The request's own open transaction may hold a row this note writes: the note gives up, never the request.
        # ``set_config(..., true)`` is ``SET LOCAL``: it ends with this note's transaction.
        await db.execute(select(func.set_config("lock_timeout", f"{LOCK_TIMEOUT_MS}ms", True)))
    row = (await db.execute(select(Session.metadata_, Session.gateway_refusal).where(Session.id == session_id))).first()
    if row is None:
        return
    metadata = dict(row[0] or {})
    named_reason, rank = named
    turn_id = str(metadata.get("device_turn_id") or "")
    earlier = row[1] if isinstance(row[1], dict) else {}
    if earlier.get("turn_id") == turn_id and int(earlier.get("rank") or RANK_POLICY) > rank:
        return
    if earlier.get("turn_id") == turn_id and (earlier.get("reason"), earlier.get("rank")) == (named_reason, rank):
        return  # an engine retrying through an outage: the turn's note already says it
    note = {"reason": named_reason[:MAX_REASON], "state": state[:40], "gateway_reason": reason[:MAX_REASON],
            "rank": rank, "at": utc_now().isoformat(), "turn_id": turn_id}
    # A device turn's model calls come through the gateway's own session: the note goes to the job's chat too.
    job_id = str(metadata.get("device_job_id") or "")
    chat_id = (await db.execute(select(DeviceJob.session_id).where(DeviceJob.id == job_id))).scalar_one_or_none() \
        if job_id else None
    targets = [session_id, *([chat_id] if chat_id else [])]
    # Only the note's own column, never a read-modify-write of the session's metadata.
    await db.execute(update(Session).where(Session.id.in_(targets)).values(gateway_refusal=note))
    await db.commit()


def clear_refusal(session: Any) -> None:
    if getattr(session, "gateway_refusal", None) is not None:
        session.gateway_refusal = None


def turn_refusal(session: Any, turn_id: str) -> str:
    note = getattr(session, "gateway_refusal", None)
    if not isinstance(note, dict) or (note.get("turn_id") and note.get("turn_id") != turn_id):
        return ""
    return str(note.get("reason") or "")


__all__ = [
    "GENERIC_ENGINE_ERRORS",
    "REASON_MODEL_GATEWAY_NEEDS_CONFIGURATION",
    "REASON_MODEL_GATEWAY_UNAVAILABLE",
    "clear_refusal",
    "note_refusal",
    "turn_reason",
    "turn_refusal",
]
