"""GitHub for the review bot: its comment webhooks, its tools and how it shows a suggestion."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pr_review_bot.comment_events import CommentEvent, make_comment
from app.services.pr_review_bot.provider_contract import ReviewBot
from app.services.pull_request_events import WebhookReader, header_value
from app.services.pull_request_events import payload_text as _text
from app.services.pull_request_events import payload_value as _get

_ISSUE, _INLINE = "issue_comment", "pull_request_review_comment"


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-github-event") in (_ISSUE, _INLINE)


def _read(payload: Any, headers: Mapping[str, str]) -> CommentEvent | None:
    if _text(payload, "action") != "created":
        return None
    inline = header_value(headers, "x-github-event") == _INLINE
    if not inline and _get(payload, "issue", "pull_request") is None:
        return None  # a comment on an issue, not on a pull request
    comment = _get(payload, "comment") or {}
    return make_comment("github", _text(payload, "repository", "full_name"),
                        _text(payload, "pull_request" if inline else "issue", "number"), _text(comment, "id"),
                        _text(comment, "user", "login"), _text(comment, "body"),
                        in_reply_to=_text(comment, "in_reply_to_id"), inline=inline)


def _suggestion(fence: str, text: str, above: int) -> str:
    return f"{fence}suggestion\n{text}\n{fence}"


COMMENTS = WebhookReader(position=0, claims=_claims, read=_read)
BOT = ReviewBot(
    list_tool="list_github_pull_request_heads",
    post_tool="post_github_pull_request_review",
    ci_tool="get_github_commit_checks",
    pr_argument="pr_number",
    suggestion=_suggestion,
    mentions=True,
    permissions=True,
)

__all__ = ["BOT", "COMMENTS"]
