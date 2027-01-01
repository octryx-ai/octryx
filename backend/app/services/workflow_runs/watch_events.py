"""External events a watching run waits for, read into one closed shape. Each installed provider package reads its own
webhooks (``watch_provider``); a call in the format of a provider that is not installed moves nothing."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from ..pull_request_events import read_webhook
from .platform import ci_states
from .watch_provider import watch_providers

PR_APPROVED, PR_MERGED, PR_DECLINED = "pr.approved", "pr.merged", "pr.declined"
CI_SUCCEEDED, CI_FAILED = "ci.succeeded", "ci.failed"
APPROVAL_DECIDED = "approval.decided"


@dataclass(frozen=True, slots=True)
class WatchEvent:
    condition: str
    provider: str = ""
    repository: str = ""
    pr_id: str = ""
    branch: str = ""
    job: str = ""
    ticket_key: str = ""
    work_state: str = ""
    approval_id: str = ""
    sha: str = ""
    workflow: str = ""
    build_number: str = ""
    reverts: str = ""
    pr_url: str = ""  # the pull request's web URL in the signed payload: its host binds the event (``watch.matches``)

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value}


# The branch a revert button creates: "revert-12-<branch>" or "revert-pr-12".
_REVERT_BRANCH = re.compile(r"^revert-(?:pr-)?(\d+)(?:-|$)")


def reverted_id(title: str, body: str, branch: str, *, phrase: re.Pattern[str] | None = None) -> str:
    # The number of the pull request this one reverts; ``phrase`` is how the provider's revert button words it.
    if phrase is not None and (found := phrase.search(body)):
        return found.group(1)
    if title.startswith("Revert ") and (found := _REVERT_BRANCH.match(branch)):
        return found.group(1)
    return ""


def ci_condition(provider: str, status: str) -> str | None:
    # The watch condition of a provider's own status word; None while the build runs or for an unknown word.
    state = ci_states.provider_states(provider).get(status)
    return {ci_states.CI_SUCCEEDED: CI_SUCCEEDED, ci_states.CI_FAILED: CI_FAILED}.get(state)


def scm_event(payload: Any, headers: Mapping[str, str]) -> WatchEvent | None:
    readers = [provider.scm for provider in watch_providers().values() if provider.scm is not None]
    return read_webhook(readers, payload, headers)


def ci_event(payload: Any, headers: Mapping[str, str]) -> WatchEvent | None:
    readers = [provider.ci for provider in watch_providers().values() if provider.ci is not None]
    return read_webhook(readers, payload, headers)


__all__ = ["APPROVAL_DECIDED", "CI_FAILED", "CI_SUCCEEDED", "PR_APPROVED", "PR_DECLINED",
           "PR_MERGED", "WatchEvent", "ci_condition", "ci_event", "reverted_id", "scm_event"]
