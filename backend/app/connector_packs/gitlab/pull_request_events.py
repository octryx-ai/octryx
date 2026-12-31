"""GitLab merge request webhooks."""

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

_HOOK, _ACTIONS = "merge request hook", frozenset({"open", "reopen"})


def _ready(attributes: Any, changes: Any) -> bool:
    if payload_text(attributes, "oldrev"):
        return True
    return any(payload_value(changes, key, "previous") is True and payload_value(changes, key, "current") is False
               for key in ("draft", "work_in_progress"))


def _claims(payload: Any, headers: Mapping[str, str]) -> bool:
    return (header_value(headers, "x-gitlab-event").lower() == _HOOK
            and payload_text(payload, "object_kind") == "merge_request")


def _read(payload: Any, headers: Mapping[str, str]) -> PullRequestEvent | None:
    attributes = payload_value(payload, "object_attributes") or {}
    action = payload_text(attributes, "action")
    pushed = action == "update" and _ready(attributes, payload_value(payload, "changes"))
    if action not in _ACTIONS and not pushed:
        return None
    repository = (payload_text(attributes, "target", "path_with_namespace")
                  or payload_text(payload, "project", "path_with_namespace"))
    source = payload_text(attributes, "source_project_id")
    target = payload_text(attributes, "target_project_id")
    return make_event("gitlab", repository, payload_text(attributes, "iid"),
                      payload_text(attributes, "last_commit", "id"), payload_text(attributes, "source_branch"),
                      payload_text(attributes, "target_branch"), title=payload_text(attributes, "title"),
                      author=payload_text(payload, "user", "username"), url=payload_text(attributes, "url"),
                      draft=bool(payload_value(attributes, "draft") or payload_value(attributes, "work_in_progress")),
                      fork=bool(source) and bool(target) and source != target)


READER = WebhookReader(position=2, claims=_claims, read=_read)

__all__ = ["READER"]
