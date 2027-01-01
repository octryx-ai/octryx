"""Bitbucket Cloud and Server / Data Center pull request webhooks."""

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

_CLOUD_KEYS = frozenset({"pullrequest:created", "pullrequest:updated"})
_SERVER_KEYS = frozenset({"pr:opened", "pr:from_ref_updated"})


def server_repository(ref: Any) -> str:
    # Bitbucket Server / Data Center names a repository by its project's key and its slug.
    project, slug = payload_text(ref, "repository", "project", "key"), payload_text(ref, "repository", "slug")
    return f"{project}/{slug}" if project and slug else ""


def _cloud(payload: Any) -> PullRequestEvent | None:
    pr = payload_value(payload, "pullrequest") or {}
    repository = (payload_text(pr, "destination", "repository", "full_name")
                  or payload_text(payload, "repository", "full_name"))
    source_repo = payload_text(pr, "source", "repository", "full_name")
    return make_event("bitbucket", repository, payload_text(pr, "id"), payload_text(pr, "source", "commit", "hash"),
                      payload_text(pr, "source", "branch", "name"), payload_text(pr, "destination", "branch", "name"),
                      title=payload_text(pr, "title"), author=payload_text(pr, "author", "display_name"),
                      author_id=payload_text(pr, "author", "account_id"),
                      url=payload_text(pr, "links", "html", "href"), draft=bool(payload_value(pr, "draft")),
                      fork=bool(source_repo) and source_repo.lower() != repository.lower())


def _server(payload: Any) -> PullRequestEvent | None:
    pr = payload_value(payload, "pullRequest") or {}
    repository = server_repository(payload_value(pr, "toRef"))
    source_repo = server_repository(payload_value(pr, "fromRef"))
    links = payload_value(pr, "links", "self")
    url = payload_text(links[0], "href") if isinstance(links, list) and links else ""
    return make_event("bitbucket", repository, payload_text(pr, "id"), payload_text(pr, "fromRef", "latestCommit"),
                      payload_text(pr, "fromRef", "displayId"), payload_text(pr, "toRef", "displayId"),
                      title=payload_text(pr, "title"), author=payload_text(pr, "author", "user", "name"), url=url,
                      draft=bool(payload_value(pr, "draft")),
                      fork=bool(source_repo) and source_repo.lower() != repository.lower())


def _is_cloud(headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-event-key") in _CLOUD_KEYS


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return _is_cloud(headers) or payload_text(payload, "eventKey") in _SERVER_KEYS


def _read(payload: Any, headers: Mapping[str, str]) -> PullRequestEvent | None:
    return _cloud(payload) if _is_cloud(headers) else _server(payload)


READER = WebhookReader(position=1, claims=_claims, read=_read)

__all__ = ["READER", "server_repository"]
