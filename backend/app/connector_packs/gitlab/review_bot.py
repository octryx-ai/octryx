"""GitLab for the review bot: its note webhooks, its tools and how it shows a suggestion."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pr_review_bot.comment_events import CommentEvent, make_comment
from app.services.pr_review_bot.provider_contract import ReviewBot
from app.services.pull_request_events import WebhookReader, header_value
from app.services.pull_request_events import payload_text as _text
from app.services.pull_request_events import payload_value as _get

_THREAD_NOTES = frozenset({"DiffNote", "DiscussionNote"})


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-gitlab-event").lower() == "note hook"


def _read(payload: Any, headers: Mapping[str, str]) -> CommentEvent | None:
    note = _get(payload, "object_attributes") or {}
    if (_text(payload, "object_kind") != "note" or _text(note, "noteable_type") != "MergeRequest"
            or _get(note, "system") is True or _text(note, "action") not in ("", "create")):
        return None
    thread = _text(note, "discussion_id") if _text(note, "type") in _THREAD_NOTES else ""
    return make_comment("gitlab", _text(payload, "project", "path_with_namespace"),
                        _text(payload, "merge_request", "iid"), _text(note, "id"), _text(payload, "user", "username"),
                        _text(note, "note"), in_reply_to=thread, inline=_text(note, "type") == "DiffNote")


def _suggestion(fence: str, text: str, above: int) -> str:
    return f"{fence}suggestion:-{above}+0\n{text}\n{fence}"


COMMENTS = WebhookReader(position=2, claims=_claims, read=_read)
BOT = ReviewBot(
    list_tool="list_gitlab_merge_request_heads",
    post_tool="post_gitlab_merge_request_review",
    ci_tool="get_gitlab_commit_checks",
    pr_argument="mr_iid",
    suggestion=_suggestion,
    mentions=True,
    permissions=True,
    old_side_lines=True,
)

__all__ = ["BOT", "COMMENTS"]
