"""How a run's pull request comments are named, pinned and found again (``external_writes``)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from ....models import WorkflowRun
from ...repository_identity import RepoRef
from .dispatch import FAILED, ToolOutcome
from .external_writes import SCM_COMMENT_PREFIX, Lookup, writes

Read = Callable[[dict[str, Any]], Awaitable[ToolOutcome]]


def _step_prefix(run: WorkflowRun, ref: RepoRef) -> str:
    return f"{SCM_COMMENT_PREFIX}{ref.provider}:{ref.path.lower()}:{run.current_node_id}:"


def comment_slot(run: WorkflowRun, ref: RepoRef, pr_id: str) -> str:
    # Without the run's id: a later run of the same step finds what an earlier one left open.
    return f"{_step_prefix(run, ref)}{pr_id}"


def _started_on(run: WorkflowRun, ref: RepoRef) -> str:
    # A comment already on its way keeps its pull request, whatever the run or the branch points to meanwhile.
    prefix = _step_prefix(run, ref)
    numbers = (slot.removeprefix(prefix) for slot in writes(run) if slot.startswith(prefix))
    return next((number for number in numbers if number.isdigit()), "")


async def pin_pull_request(run: WorkflowRun, ref: RepoRef, read: Read) -> str | ToolOutcome:
    known = _started_on(run, ref) or str(dict(run.pull_request or {}).get("id") or "")
    if known:
        return known
    if not run.branch:
        return ToolOutcome(FAILED, reason="the run has no pull request and no branch to comment on")
    listed = await read({})
    pulls = listed.result.get("pull_requests")
    if not listed.ok or not isinstance(pulls, list):
        return ToolOutcome(FAILED, listed.result, "the pull request of the run's branch could not be read: "
                           f"{listed.reason or 'no list'}"[:500], failure_class=listed.failure_class)
    numbers = [str(pull["number"]) for pull in pulls if pull.get("number") and pull.get("source_branch") == run.branch
               and str(pull.get("head_repository") or ref.path).lower() == ref.path.lower()]
    if len(numbers) == 1:
        return numbers[0]
    if not numbers:
        return ToolOutcome(FAILED, reason=f"no open pull request of branch {run.branch}")
    return ToolOutcome(FAILED, reason=f"branch {run.branch} has several open pull requests "
                                      f"({', '.join(f'#{number}' for number in numbers)}): keep one, then retry")


def comment_lookup(read: Read, pr_id: str) -> Lookup:
    async def lookup(reference: str) -> dict[str, Any] | None:
        listed = await read({"comments_pr_id": pr_id})
        comments = listed.result.get("comments")
        if not listed.ok or not isinstance(comments, list):
            return None
        found = next((item for item in comments if reference in str(item.get("body") or "")), None)
        return {"comment_id": str(found.get("id") or ""), "pr_id": pr_id} if found else {}

    return lookup


__all__ = ["comment_lookup", "comment_slot", "pin_pull_request"]
