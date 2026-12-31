"""GitLab events a watching run waits for: merge requests and pipelines."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from app.services.pull_request_events import WebhookReader, payload_text, payload_value
from app.services.workflow_runs.watch_events import (
    PR_APPROVED,
    PR_DECLINED,
    PR_MERGED,
    WatchEvent,
    ci_condition,
    reverted_id,
)
from app.services.workflow_runs.watch_provider import WatchProvider

_ACTIONS = {"merge": PR_MERGED, "close": PR_DECLINED, "approved": PR_APPROVED}
_REVERTS = re.compile(r"\breverts merge request !(\d+)", re.I)

def _claims_scm(payload: Any, _headers: Mapping[str, str]) -> bool:
    return payload_text(payload, "object_kind") == "merge_request"


def _read_scm(payload: Any, _headers: Mapping[str, str]) -> WatchEvent | None:
    attributes = payload_value(payload, "object_attributes") or {}
    condition = _ACTIONS.get(payload_text(attributes, "action"))
    if condition is None:
        return None
    reverts = reverted_id(payload_text(attributes, "title"), payload_text(attributes, "description"),
                          payload_text(attributes, "source_branch"),
                          phrase=_REVERTS) if condition == PR_MERGED else ""
    return WatchEvent(condition, "gitlab", payload_text(payload, "project", "path_with_namespace"),
                      payload_text(attributes, "iid"), reverts=reverts, pr_url=payload_text(attributes, "url"))


def _claims_ci(payload: Any, _headers: Mapping[str, str]) -> bool:
    return payload_text(payload, "object_kind") == "pipeline"


def _read_ci(payload: Any, _headers: Mapping[str, str]) -> WatchEvent | None:
    condition = ci_condition("gitlab", payload_text(payload, "object_attributes", "status"))
    if condition is None:
        return None
    return WatchEvent(condition, "gitlab", payload_text(payload, "project", "path_with_namespace"),
                      branch=payload_text(payload, "object_attributes", "ref"),
                      sha=payload_text(payload, "object_attributes", "sha"))


WATCH = WatchProvider(
    scm=WebhookReader(position=1, claims=_claims_scm, read=_read_scm),
    ci=WebhookReader(position=2, claims=_claims_ci, read=_read_ci),
)

__all__ = ["WATCH"]
