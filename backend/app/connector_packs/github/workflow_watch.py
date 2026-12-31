"""GitHub events a watching run waits for: pull requests, reviews and Actions runs."""

from __future__ import annotations

import re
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

_REVIEW = "pull_request_review"
_REVERTS = re.compile(r"\bReverts [\w.-]+/[\w.-]+#(\d+)")


def _event_name(headers: Mapping[str, str]) -> str:
    return header_value(headers, "x-github-event")


def _claims_scm(_payload: Any, headers: Mapping[str, str]) -> bool:
    return _event_name(headers) in ("pull_request", _REVIEW)


def _read_scm(payload: Any, headers: Mapping[str, str]) -> WatchEvent | None:
    pull = payload_value(payload, "pull_request") or {}
    repository, number = payload_text(payload, "repository", "full_name"), payload_text(pull, "number")
    url = payload_text(pull, "html_url")
    if _event_name(headers) == _REVIEW:
        approved = payload_text(payload, "review", "state").lower() == "approved"
        return WatchEvent(PR_APPROVED, "github", repository, number, pr_url=url) if approved else None
    if payload_text(payload, "action") != "closed":
        return None
    if not payload_value(pull, "merged"):
        return WatchEvent(PR_DECLINED, "github", repository, number, pr_url=url)
    reverts = reverted_id(payload_text(pull, "title"), payload_text(pull, "body"), payload_text(pull, "head", "ref"),
                          phrase=_REVERTS)
    return WatchEvent(PR_MERGED, "github", repository, number, reverts=reverts, pr_url=url)


def _claims_ci(_payload: Any, headers: Mapping[str, str]) -> bool:
    return _event_name(headers) == "workflow_run"


def _read_ci(payload: Any, _headers: Mapping[str, str]) -> WatchEvent | None:
    condition = ci_condition("github", payload_text(payload, "workflow_run", "conclusion"))
    if payload_text(payload, "action") != "completed" or condition is None:
        return None
    return WatchEvent(condition, "github", payload_text(payload, "repository", "full_name"),
                      branch=payload_text(payload, "workflow_run", "head_branch"),
                      sha=payload_text(payload, "workflow_run", "head_sha"),
                      workflow=payload_text(payload, "workflow_run", "name"))


def _ci_decides(event: WatchEvent, target: dict[str, Any]) -> bool:
    from app.services.workflow_runs.watch_matching import same_value

    if target.get("workflow"):
        return same_value(event.workflow, target.get("workflow"))
    # Without a named workflow a success event of one workflow proves nothing about the others: the poll judges all
    # workflows of the commit together. A failure of any workflow fails the commit.
    return event.condition == CI_FAILED


WATCH = WatchProvider(
    scm=WebhookReader(position=0, claims=_claims_scm, read=_read_scm),
    ci=WebhookReader(position=1, claims=_claims_ci, read=_read_ci),
    ci_decides=_ci_decides,
    ci_access_reason="github_actions_unreadable",
)

__all__ = ["WATCH"]
