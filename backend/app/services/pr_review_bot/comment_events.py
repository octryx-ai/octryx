"""A pull request comment, from a webhook or from the sync's poll, in the one shape ``commands`` reads. The webhook
payloads are read by the installed provider packages (their ``review_bot`` module, ``COMMENTS``)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ...connector_registry import provider_modules
from ..pull_request_events import read_webhook


@dataclass(frozen=True, slots=True)
class CommentEvent:
    repository: str  # ``<provider>:<path>``
    pr_id: str
    comment_id: str
    author: str  # the login, username or nickname the provider names the person by
    body: str
    #: The provider's account id, where its people are linked by one; empty elsewhere.
    author_id: str = ""
    in_reply_to: str = ""  # the comment it answers ('' for a new one)
    inline: bool = False  # on a diff line (in a finding's thread)

    @property
    def provider(self) -> str:
        return self.repository.partition(":")[0]

    @property
    def thread_root(self) -> str:
        return self.in_reply_to or self.comment_id


def make_comment(provider: str, path: str, pr_id: str, comment_id: str, author: str, body: str,
                 **facts: Any) -> CommentEvent | None:
    if not path or "/" not in path or not pr_id or not comment_id or not body:
        return None
    return CommentEvent(f"{provider}:{path}", pr_id, comment_id, author, body, **facts)


def comment_event(payload: Any, headers: Mapping[str, str]) -> CommentEvent | None:
    readers = [module.COMMENTS for module in provider_modules("review_bot", point="review.bot").values()]
    return read_webhook(readers, payload, headers)


def listed_comment(repository: str, item: Mapping[str, Any]) -> CommentEvent | None:
    provider, _, path = repository.partition(":")
    module = provider_modules("review_bot", point="review.bot").get(provider)
    if module is None:
        return None
    account_id = str(item.get("author_id") or "") if module.BOT.account_ids else ""
    return make_comment(provider, path, str(item.get("pr") or ""), str(item.get("id") or ""),
                        str(item.get("author") or ""), str(item.get("body") or ""), author_id=account_id,
                        in_reply_to=str(item.get("in_reply_to") or ""), inline=bool(item.get("inline")))


__all__ = ["CommentEvent", "comment_event", "listed_comment", "make_comment"]
