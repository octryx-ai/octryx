"""Payload builders for the call monitoring panel: the calls in progress and the events of one call."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..services.speaker.enrollment_overview import ActiveEnrollment, active_enrollments, enrolled_speakers
from ..services.teams_call_state.call_audio import is_bot_speaking
from ..services.teams_calling.live_calls import (
    LiveCall,
    LiveCallSegment,
    live_call,
    live_calls,
    recording_queue_size,
    temp_audio_count,
)

__all__ = ["build_call_events_payload", "build_live_calls_payload"]


def _graph_calls() -> dict[str, dict]:
    from ..plugins import plugin_manager

    return {
        call_id: {**info, "channel_instance_id": channel_id}
        for channel_id, channel in plugin_manager.get_channels_for_plugin("msteams")
        for call_id, info in channel.active_calls().items()
    }


def _segment(segment: LiveCallSegment) -> dict:
    return {
        "start_ms": segment.start_ms,
        "end_ms": segment.end_ms,
        "speaker": segment.speaker_name or segment.speaker_label or "Unknown",
        "speaker_source": segment.speaker_source,
        "text": segment.text,
        "timestamp": segment.timestamp.isoformat() if segment.timestamp else None,
    }


def _enrollment(enrollment: ActiveEnrollment | None) -> dict | None:
    if enrollment is None:
        return None
    return {
        "speaker_name": enrollment.speaker_name,
        "state": enrollment.state,
        "project_id": enrollment.project_id,
    }


def _tracked_call(call: LiveCall, graph_calls: dict[str, dict], enrollment: ActiveEnrollment | None) -> dict:
    graph_info = graph_calls.get(call.call_id, {})
    return {
        "call_id": call.call_id,
        "project_id": call.project_id,
        "channel_id": call.channel_id,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "duration_ms": call.audio_ms_offset,
        "db_session_id": call.db_session_id,
        "segments": [_segment(segment) for segment in call.segments],
        "segment_count": len(call.segments),
        "is_bot_speaking": call.is_bot_speaking,
        "enrollment": _enrollment(enrollment),
        "caller_display_name": graph_info.get("caller_display_name", ""),
        "caller_id": graph_info.get("caller_id", ""),
        "is_direct_call": graph_info.get("is_direct_call", False),
        "is_graph_active": call.call_id in graph_calls,
    }


def _untracked_call(call_id: str, info: dict) -> dict:
    return {
        "call_id": call_id,
        "project_id": info.get("project_id", ""),
        "channel_id": info.get("channel_id", ""),
        "started_at": None,
        "duration_ms": 0,
        "db_session_id": None,
        "segments": [],
        "segment_count": 0,
        "is_bot_speaking": is_bot_speaking(call_id),
        "enrollment": None,
        "caller_display_name": info.get("caller_display_name", ""),
        "caller_id": info.get("caller_id", ""),
        "is_direct_call": info.get("is_direct_call", False),
        "is_graph_active": True,
    }


def _speakers() -> dict[str, dict]:
    return {
        f"{speaker.project_id}:{speaker.name}": {
            "name": speaker.name,
            "project_id": speaker.project_id,
            "enrolled_at": speaker.enrolled_at,
            "embedding_dim": speaker.embedding_dim,
        }
        for speaker in enrolled_speakers()
    }


def build_live_calls_payload() -> dict[str, Any]:
    graph_calls, tracked, enrollments = _graph_calls(), live_calls(), active_enrollments()
    calls = [_tracked_call(call, graph_calls, enrollments.get(call_id)) for call_id, call in tracked.items()]
    calls.extend(_untracked_call(call_id, info) for call_id, info in graph_calls.items() if call_id not in tracked)
    speakers = _speakers()
    return {
        "calls": sorted(calls, key=lambda call: call["started_at"] or "", reverse=True),
        "stats": {
            "active_calls": len(graph_calls),
            "tracked_sessions": len(tracked),
            "recording_queue_size": recording_queue_size(),
            "temp_audio_files": temp_audio_count(),
            "active_enrollments": len(enrollments),
            "enrolled_speakers": len(speakers),
        },
        "enrolled_speakers": speakers,
    }


async def _session_messages(db: AsyncSession, session_id: str) -> list[dict]:
    from ..models import Message

    result = await db.execute(
        select(Message).where(Message.session_id == session_id).order_by(Message.created_at.asc())
    )
    return [
        {
            "id": message.id,
            "role": message.role,
            "content": message.content[:500] if message.content else "",
            "created_at": message.created_at.isoformat() if message.created_at else None,
        }
        for message in result.scalars().all()
    ]


async def _ended_call_events(db: AsyncSession, call_id: str) -> dict[str, Any]:
    from ..models import Session

    result = await db.execute(
        select(Session)
        .where(Session.agent_type == "teams_call")
        .where(func.json_extract(Session.metadata_, "$.call_id") == call_id)
        .order_by(Session.started_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if not session:
        return {"messages": [], "transcript": "", "segments": []}

    meta = dict(session.metadata_ or {})
    return {
        "messages": await _session_messages(db, session.id),
        "transcript": meta.get("transcript_text", ""),
        "segments": meta.get("segments_data", []),
    }


async def build_call_events_payload(db: AsyncSession, call_id: str) -> dict[str, Any]:
    call = live_call(call_id)
    if call is None:
        return await _ended_call_events(db, call_id)
    return {
        "messages": await _session_messages(db, call.db_session_id) if call.db_session_id else [],
        "transcript": call.transcript_text,
        "segments": [_segment(segment) for segment in call.segments],
    }
