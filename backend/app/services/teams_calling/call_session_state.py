# ruff: noqa: E501
"""The database session of a Teams call; the in-memory call state is owned by ``teams_call_state``."""

from __future__ import annotations

import logging
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import async_session_factory
from ...models import Message, Session
from ...time_utils import utc_now
from ..teams_call_state.call_audio import get_temp_audio, is_bot_speaking, publish_temp_audio, signal_playback_done
from ..teams_call_state.call_transcript import (
    CallSessionState,
    TranscriptSegment,
    cleanup_call_state,
    find_call_state,
    get_call_state,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CallDbSession:
    session_id: str | None
    state: str | None = None


async def ensure_call_db_session(
    call_id: str,
    project_id: str,
    channel_id: str,
    db: AsyncSession,
    *,
    caller_id: str | None,
) -> CallDbSession:
    state = get_call_state(call_id)
    if state.db_session_id:
        return CallDbSession(state.db_session_id)

    from .call_owner import resolve_call_owner

    owner = await resolve_call_owner(db, channel_id=channel_id, project_id=project_id or None, caller_id=caller_id)
    if owner.user_id is None:
        logger.warning("Teams call session refused: call_id=%s state=%s", call_id, owner.state)
        return CallDbSession(None, owner.state)

    session = Session(
        id=str(uuid.uuid4()),
        user_id=owner.user_id,
        project_id=project_id or None,
        agent_type="teams_call",
        status="active",
        origin="channel",
        metadata_={
            "call_id": call_id,
            "channel_id": channel_id,
            "source": "teams_calling",
        },
    )
    db.add(session)
    await db.flush()

    state.db_session_id = session.id
    logger.info("Created chat session %s for call %s", session.id, call_id)
    return CallDbSession(session.id)


async def add_call_message(
    session_id: str,
    role: str,
    content: str,
    db: AsyncSession,
) -> None:
    msg = Message(
        id=str(uuid.uuid4()),
        session_id=session_id,
        role=role,
        content=content,
    )
    db.add(msg)
    await db.flush()


async def _add_meeting_summary(state: CallSessionState, db_session_id: str, transcript: str, db: AsyncSession) -> None:
    call_id = state.call_id
    print(
        f"[CALL DEBUG] Generating meeting summary for {call_id} ({len(state.segments)} segments)",
        file=sys.stderr,
        flush=True,
    )
    try:
        from .agent_orchestration import generate_meeting_summary

        summary = await generate_meeting_summary(transcript, state.channel_id, state.project_id, db)
        if summary:
            await add_call_message(db_session_id, "assistant", summary, db)
            print(
                f"[CALL DEBUG] Meeting summary saved for {call_id}: chars={len(summary)}",
                file=sys.stderr,
                flush=True,
            )
    except Exception as _sum_err:
        print(
            f"[CALL DEBUG] Meeting summary generation failed: error_type={type(_sum_err).__name__}",
            file=sys.stderr,
            flush=True,
        )
        logger.exception("Meeting summary failed for call %s", call_id)


def _segment_record(seg: TranscriptSegment) -> dict:
    return {
        "start_ms": seg.start_ms,
        "end_ms": seg.end_ms,
        "speaker": seg.speaker_name or seg.speaker_label or "Unknown",
        "speaker_source": seg.speaker_source,
        "text": seg.text,
        "timestamp": seg.timestamp.isoformat() if seg.timestamp else None,
    }


async def close_call_db_session(call_id: str, error: str | None = None) -> None:
    state = find_call_state(call_id)
    if not state or not state.db_session_id:
        # Still cleanup state even if no session
        cleanup_call_state(call_id)
        return

    transcript = state.transcript_text
    db_session_id = state.db_session_id

    async with async_session_factory() as db:
        # Generate meeting summary if there's meaningful transcript
        if transcript and len(state.segments) >= 2:
            await _add_meeting_summary(state, db_session_id, transcript, db)

        result = await db.execute(select(Session).where(Session.id == db_session_id))
        session = result.scalar_one_or_none()
        if session:
            session.status = "failed" if error else "completed"
            session.ended_at = utc_now()
            meta = dict(session.metadata_ or {})
            if error:
                meta["last_error"] = error[:500]
            meta["transcript_segments"] = len(state.segments)
            meta["transcript_duration_ms"] = state.audio_ms_offset
            # Persist full segment data so transcript is available after call ends
            meta["segments_data"] = [_segment_record(seg) for seg in state.segments]
            meta["transcript_text"] = transcript
            meta["caller_display_name"] = getattr(state, "caller_display_name", None)
            session.metadata_ = meta
            await db.commit()

    # Cleanup call state after everything is persisted
    cleanup_call_state(call_id)


__all__ = [
    "CallDbSession",
    "CallSessionState",
    "TranscriptSegment",
    "add_call_message",
    "cleanup_call_state",
    "close_call_db_session",
    "ensure_call_db_session",
    "get_call_state",
    "get_temp_audio",
    "is_bot_speaking",
    "publish_temp_audio",
    "signal_playback_done",
]
