"""Silence is not an ending: a silent Claude Code session is closed for everyone else and reopens when it returns."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentPresence, Session
from .allowance import Allowance
from .engine_keys import can_resume_after_silence

END_REASON_KEY = "end_reason"
HEARTBEAT_EXPIRED = "heartbeat_expired"
PRESENCE_EXPIRED = "presence_expired"
PRESENCE_REMOVED = "presence_removed"
PRESENCE_MISSING = "presence_missing"
OUTCOME_UNCONFIRMED = "unconfirmed"


def end_silent(session: Session, now: datetime) -> None:
    if session.ended_at is None and session.status == "active":
        session.status = "cancelled"
        session.ended_at = now
        session.metadata_ = {**(session.metadata_ or {}), END_REASON_KEY: HEARTBEAT_EXPIRED}


def end_unconfirmed(session: Session, now: datetime, reason: str) -> None:
    session.status, session.ended_at = OUTCOME_UNCONFIRMED, now
    session.metadata_ = {**(session.metadata_ or {}), END_REASON_KEY: reason}


def reopen(session: Session) -> None:
    session.status, session.ended_at = "active", None
    session.metadata_ = {key: value for key, value in (session.metadata_ or {}).items() if key != END_REASON_KEY}


def lapse(row: AgentPresence, session: Session, now: datetime) -> None:
    # A sleeping laptop looks like a killed launcher. The seat credential keeps its own expiry and the claims
    # keep their own lease, so a session that returns has lost nothing.
    row.state, row.stopped_at, row.last_text = "stopped", now, None
    end_silent(session, now)


async def _lapsed_session(db: AsyncSession, row: AgentPresence) -> Session | None:
    if row.stopped_at is None or not row.session_id:
        return None
    session = await db.get(Session, row.session_id)
    metadata = (session.metadata_ or {}) if session is not None else {}
    if metadata.get(END_REASON_KEY) != HEARTBEAT_EXPIRED or not can_resume_after_silence(metadata):
        return None
    return session


async def is_open(db: AsyncSession, row: AgentPresence) -> bool:
    return row.stopped_at is None or await _lapsed_session(db, row) is not None


async def resume(db: AsyncSession, row: AgentPresence) -> bool:
    if row.stopped_at is None:
        return True
    session = await _lapsed_session(db, row)
    if session is None:
        return False
    allowance = Allowance(row.five_hour_pct, row.five_hour_resets_at, row.seven_day_pct, row.seven_day_resets_at,
                          row.allowance_status)
    row.state, row.stopped_at = "limit_reached" if allowance.limit_reached else "active", None
    reopen(session)
    return True


__all__ = ["END_REASON_KEY", "HEARTBEAT_EXPIRED", "OUTCOME_UNCONFIRMED", "PRESENCE_EXPIRED", "PRESENCE_MISSING",
           "PRESENCE_REMOVED", "end_silent", "end_unconfirmed", "is_open", "lapse", "reopen", "resume"]
