"""The GitHub Actions runs of a run's commit or branch."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from . import ci_tests
from .ci import CiResult, aggregate, head_sha
from .ci_states import CI_FAILED, CI_RUNNING, CI_SUCCEEDED, CI_UNKNOWN, CiProvider

STATES = {"success": CI_SUCCEEDED, "failure": CI_FAILED, "cancelled": CI_FAILED, "timed_out": CI_FAILED}


def _state(item: dict[str, Any]) -> str:
    if item.get("status") != "completed":
        return CI_RUNNING
    return STATES.get(str(item.get("conclusion")), CI_UNKNOWN)


async def read_branch(db: AsyncSession, run: WorkflowRun, ref: Any, workflow: str, dispatch: Any) -> CiResult:
    head = head_sha(run)
    outcome = await dispatch(db, run, "list_github_action_runs",
                             {**ref.args(), "branch": run.branch, "limit": 30 if head or workflow else 1},
                             capability_class="read_only")
    if not outcome.ok:
        status = re.search(r"\b(401|403|404)\b", str(outcome.result.get("status_code") or outcome.reason or ""))
        if status:
            return CiResult("github", CI_UNKNOWN, sha=head, access_error=True, reason=(
                f"Cannot read GitHub Actions (HTTP {status[1]}). Check the repository and Actions read access."))
        return CiResult("github", CI_UNKNOWN, sha=head, reason=outcome.reason or "GitHub Actions read failed")
    runs = outcome.result.get("workflow_runs")
    if not isinstance(runs, list):
        return CiResult("github", CI_UNKNOWN, sha=head, reason="missing Actions run list")
    if not head:
        latest = next((item for item in runs if not workflow or item.get("name") == workflow), None)
        if latest is None:
            return CiResult("github", CI_UNKNOWN, reason="no matching Actions run for the branch",
                            no_build=not runs and not workflow, access_error=False)
        return CiResult("github", _state(latest), str(latest.get("html_url") or ""), access_error=False)
    mine = [item for item in runs if str(item.get("head_sha") or "") == head
            and (not workflow or str(item.get("name") or "") == workflow)]
    # Several runs of one workflow for the commit (a re-run): the newest decides for that workflow.
    newest: dict[str, dict[str, Any]] = {}
    for item in mine:
        newest.setdefault(str(item.get("name") or item.get("id")), item)
    state = aggregate([_state(item) for item in newest.values()])
    url = next((str(item.get("html_url") or "") for item in newest.values()), "")
    reason = "" if newest else f"no {('workflow ' + workflow) if workflow else 'Actions run'} for {head[:12]} yet"
    tests = await ci_tests.github_tests(db, run, ref, list(newest.values())) if state in (
        CI_SUCCEEDED, CI_FAILED) else None
    return CiResult("github", state, url, reason, sha=head, tests=tests,
                    no_build=not runs and not workflow, access_error=False)


CI = CiProvider("github", "GitHub", STATES, read_branch=read_branch)

__all__ = ["CI"]
