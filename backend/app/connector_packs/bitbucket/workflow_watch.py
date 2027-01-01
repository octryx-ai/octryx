"""Bitbucket Cloud and Server / Data Center events a watching run waits for: pull requests and commit statuses."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pull_request_events import WebhookReader, header_value, payload_text, payload_value
from app.services.workflow_runs.watch_events import (
    CI_FAILED,
    PR_APPROVED,
    PR_DECLINED,
    PR_MERGED,
    WatchEvent,
    ci_condition,
    reverted_id,
)
from app.services.workflow_runs.watch_provider import WatchProvider

from .pull_request_events import server_repository

# Cloud names its event in the ``X-Event-Key`` header, Server / Data Center in the body's ``eventKey``.
_CLOUD = {"pullrequest:fulfilled": PR_MERGED, "pullrequest:rejected": PR_DECLINED, "pullrequest:approved": PR_APPROVED}
_SERVER = {"pr:merged": PR_MERGED, "pr:declined": PR_DECLINED, "pr:reviewer:approved": PR_APPROVED}
_STATUS_EVENTS = frozenset({"repo:commit_status_created", "repo:commit_status_updated"})

def _is_cloud(headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-event-key").startswith("pullrequest:")


def _claims_scm(payload: Any, headers: Mapping[str, str]) -> bool:
    return _is_cloud(headers) or payload_text(payload, "eventKey") in _SERVER


def _cloud(payload: Any, condition: str | None) -> WatchEvent | None:
    if condition is None:
        return None
    pull = payload_value(payload, "pullrequest") or {}
    return WatchEvent(condition, "bitbucket", payload_text(payload, "repository", "full_name"),
                      payload_text(pull, "id"), pr_url=payload_text(pull, "links", "html", "href"),
                      reverts=_reverts(pull, condition, payload_text(pull, "source", "branch", "name")))


def _server(payload: Any, condition: str) -> WatchEvent:
    pull = payload_value(payload, "pullRequest") or {}
    links = payload_value(pull, "links", "self")
    return WatchEvent(condition, "bitbucket", server_repository(payload_value(pull, "toRef")),
                      payload_text(pull, "id"),
                      pr_url=payload_text(links[0], "href") if isinstance(links, list) and links else "",
                      reverts=_reverts(pull, condition, payload_text(pull, "fromRef", "displayId")))


def _reverts(pull: Any, condition: str, branch: str) -> str:
    if condition != PR_MERGED:
        return ""
    return reverted_id(payload_text(pull, "title"), payload_text(pull, "description"), branch)


def _read_scm(payload: Any, headers: Mapping[str, str]) -> WatchEvent | None:
    if _is_cloud(headers):
        return _cloud(payload, _CLOUD.get(header_value(headers, "x-event-key")))
    return _server(payload, _SERVER[payload_text(payload, "eventKey")])


def _claims_ci(_payload: Any, headers: Mapping[str, str]) -> bool:
    return header_value(headers, "x-event-key") in _STATUS_EVENTS


def _read_ci(payload: Any, _headers: Mapping[str, str]) -> WatchEvent | None:
    condition = ci_condition("bitbucket", payload_text(payload, "commit_status", "state").upper())
    if condition is None:
        return None
    return WatchEvent(condition, "bitbucket", payload_text(payload, "repository", "full_name"),
                      branch=payload_text(payload, "commit_status", "refname"),
                      sha=payload_text(payload, "commit_status", "commit", "hash"))


def _ci_decides(event: WatchEvent, _target: dict[str, Any]) -> bool:
    # One commit status of several (Pipelines and other reporters) proves nothing about the others: a failure fails
    # the commit; success is judged by the poll over all statuses of the commit.
    return event.condition == CI_FAILED


def _approved(result: dict[str, Any]) -> bool:
    return any(isinstance(item, dict) and item.get("approved") for item in result.get("reviewers") or [])


WATCH = WatchProvider(
    scm=WebhookReader(position=2, claims=_claims_scm, read=_read_scm),
    ci=WebhookReader(position=0, claims=_claims_ci, read=_read_ci),
    ci_decides=_ci_decides,
    approved=_approved,
)

__all__ = ["WATCH"]
