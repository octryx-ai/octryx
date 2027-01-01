"""The GitLab pipelines of a run's commit or branch."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from . import ci_tests
from .ci import CiResult, head_sha
from .ci_states import CI_FAILED, CI_RUNNING, CI_SUCCEEDED, CI_UNKNOWN, CiProvider

STATES = {"success": CI_SUCCEEDED, "failed": CI_FAILED, "canceled": CI_FAILED, "running": CI_RUNNING,
          "pending": CI_RUNNING, "created": CI_RUNNING}


async def read_branch(db: AsyncSession, run: WorkflowRun, ref: Any, _workflow: str, dispatch: Any) -> CiResult:
    head = head_sha(run)
    outcome = await dispatch(db, run, "list_gitlab_pipelines",
                             {**ref.args(), "ref": run.branch, "limit": 20 if head else 1},
                             capability_class="read_only")
    if not outcome.ok:
        return CiResult("gitlab", CI_UNKNOWN, reason=outcome.reason or "pipeline read failed", sha=head)
    pipelines = outcome.result.get("pipelines")
    if not isinstance(pipelines, list):
        return CiResult("gitlab", CI_UNKNOWN, reason="missing pipeline list", sha=head)
    if not pipelines:
        return CiResult("gitlab", CI_RUNNING if head else CI_UNKNOWN, reason="no pipeline for the branch",
                        sha=head, no_build=True)
    if head:
        pipelines = [item for item in pipelines if str(item.get("sha") or "") == head]
        if not pipelines:
            return CiResult("gitlab", CI_RUNNING, reason=f"no pipeline for {head[:12]} yet", sha=head)
    newest = pipelines[0]
    state = STATES.get(str(newest.get("status")), CI_UNKNOWN)
    tests = await ci_tests.gitlab_tests(db, run, ref, str(newest.get("id") or "")) if head and state in (
        CI_SUCCEEDED, CI_FAILED) else None
    return CiResult("gitlab", state, str(newest.get("web_url") or ""), sha=head, tests=tests)


CI = CiProvider("gitlab", "GitLab", STATES, read_branch=read_branch)

__all__ = ["CI"]
