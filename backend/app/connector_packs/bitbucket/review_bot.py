"""Bitbucket Cloud and Server / Data Center for the review bot: comment webhooks, tools and build states."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pr_review_bot.comment_events import CommentEvent, make_comment
from app.services.pr_review_bot.provider_contract import ReviewBot
from app.services.pull_request_events import WebhookReader, header_value
from app.services.pull_request_events import payload_text as _text
from app.services.pull_request_events import payload_value as _get

from .pull_request_events import server_repository

_CLOUD, _SERVER = "pullrequest:comment_created", "pr:comment:added"
_STATES = {"SUCCESSFUL": "success", "FAILED": "failure", "STOPPED": "failure", "INPROGRESS": "pending"}


def _is_cloud(headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-event-key") == _CLOUD


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return _is_cloud(headers) or _text(payload, "eventKey") == _SERVER


def _read(payload: Any, headers: Mapping[str, str]) -> CommentEvent | None:
    comment = _get(payload, "comment") or {}
    if _is_cloud(headers):
        user = _get(comment, "user")
        return make_comment("bitbucket", _text(payload, "repository", "full_name"), _text(payload, "pullrequest", "id"),
                            _text(comment, "id"), _text(user, "nickname") or _text(user, "display_name"),
                            _text(comment, "content", "raw"), author_id=_text(user, "account_id"),
                            in_reply_to=_text(comment, "parent", "id"), inline=bool(_get(comment, "inline")))
    pr = _get(payload, "pullRequest") or {}
    return make_comment("bitbucket", server_repository(_get(pr, "toRef")), _text(pr, "id"), _text(comment, "id"),
                        _text(comment, "author", "name"), _text(comment, "text"),
                        in_reply_to=_text(payload, "commentParentId"))


def _checks(answer: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": str(item.get("name") or item.get("key") or ""),
             "state": _STATES.get(str(item.get("state") or "").upper(), "other"), "url": str(item.get("url") or ""),
             "description": str(item.get("description") or ""), "key": str(item.get("key") or "")}
            for item in answer.get("statuses") or [] if isinstance(item, dict)]


COMMENTS = WebhookReader(position=1, claims=_claims, read=_read)
BOT = ReviewBot(
    list_tool="list_bitbucket_pull_request_heads",
    post_tool="post_bitbucket_pull_request_review",
    ci_tool="get_bitbucket_build_statuses",
    pr_argument="pr_id",
    checks=_checks,
    account_ids=True,
)

__all__ = ["BOT", "COMMENTS"]
