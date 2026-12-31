"""A scan report remembered in its conversation's stored state (``content_conversation.state``)."""

from __future__ import annotations

from ..content_conversation.state import (
    CHAT_CONVERSATION,
    CLAUDE_SESSION_HEADER,
    EMPTY_STATE,
    SESSION_WIDE,
    ConversationState,
    conversation_key,
    latest_by_session,
    load_state,
    remember_findings,
)
from ..content_detection.scanner import ScanReport


async def remember(session_id: str | None, key: str, report: ScanReport, *, policy_id: str | None = None,
                   decision_id: str | None = None, route_to: str = "") -> None:
    await remember_findings(session_id, key, categories=report.categories, counts=report.counts(),
                            policy_id=policy_id, decision_id=decision_id, route_to=route_to)


__all__ = [
    "CHAT_CONVERSATION",
    "CLAUDE_SESSION_HEADER",
    "EMPTY_STATE",
    "SESSION_WIDE",
    "ConversationState",
    "conversation_key",
    "latest_by_session",
    "load_state",
    "remember",
]
