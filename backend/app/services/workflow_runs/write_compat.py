"""Stable import path for stored workflow receipts."""

from app.compatibility.work import (
    COMMENT_PREFIX,
    FOLLOW_UP_SLOT,
    ISSUE_PREFIX,
    RAW_STATUS_KEYS,
    ROUND_PREFIX,
    STORY_SLOT,
    TICKET_SLOT,
    link_slot,
    stored_reply,
    ticket_project,
    tracker_reply,
)

__all__ = [
    "COMMENT_PREFIX", "FOLLOW_UP_SLOT", "ISSUE_PREFIX", "RAW_STATUS_KEYS", "ROUND_PREFIX", "STORY_SLOT",
    "TICKET_SLOT", "link_slot", "stored_reply", "ticket_project", "tracker_reply",
]
