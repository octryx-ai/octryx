"""GitHub pull request webhooks."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pull_request_events import (
    PullRequestEvent,
    WebhookReader,
    header_value,
    make_event,
    payload_text,
    payload_value,
)

_ACTIONS = frozenset({"opened", "reopened", "synchronize", "ready_for_review"})


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-github-event") == "pull_request"


def _read(payload: Any, headers: Mapping[str, str]) -> PullRequestEvent | None:
    if payload_text(payload, "action") not in _ACTIONS:
        return None
    pr = payload_value(payload, "pull_request") or {}
    base_repo, head_repo = payload_text(pr, "base", "repo", "full_name"), payload_text(pr, "head", "repo", "full_name")
    repository = base_repo or payload_text(payload, "repository", "full_name")
    return make_event("github", repository, payload_text(pr, "number"), payload_text(pr, "head", "sha"),
                      payload_text(pr, "head", "ref"), payload_text(pr, "base", "ref"),
                      title=payload_text(pr, "title"), author=payload_text(pr, "user", "login"),
                      url=payload_text(pr, "html_url"), draft=bool(payload_value(pr, "draft")),
                      fork=bool(head_repo) and head_repo.lower() != repository.lower())


READER = WebhookReader(position=0, claims=_claims, read=_read)

__all__ = ["READER"]
