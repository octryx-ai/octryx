"""The build statuses Bitbucket keeps for a run's commit or branch."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from . import ci_tests
from .ci import CiResult, aggregate, head_sha
from .ci_states import CI_FAILED, CI_RUNNING, CI_SUCCEEDED, CI_UNKNOWN, CiProvider

STATES = {"SUCCESSFUL": CI_SUCCEEDED, "FAILED": CI_FAILED, "INPROGRESS": CI_RUNNING, "STOPPED": CI_FAILED}


async def read_branch(db: AsyncSession, run: WorkflowRun, ref: Any, _workflow: str, dispatch: Any) -> CiResult:
    head = head_sha(run)
    outcome = await dispatch(db, run, "get_bitbucket_build_statuses",
                             {**ref.args(), **({"commit": head} if head else {"branch": run.branch}),
                              "include_test_reports": True}, capability_class="read_only")
    if not outcome.ok:
        return CiResult("bitbucket", CI_UNKNOWN, reason=outcome.reason or f"branch '{run.branch}' not found", sha=head)
    statuses = outcome.result.get("statuses")
    if not isinstance(statuses, list):
        return CiResult("bitbucket", CI_UNKNOWN, reason="missing build statuses", sha=head)
    if not statuses:
        if head:
            return CiResult("bitbucket", CI_RUNNING, reason="no build status for the pushed commit yet",
                            sha=head, no_build=True)
        return CiResult("bitbucket", CI_UNKNOWN, reason="no build status for the branch head", no_build=True)
    state = aggregate([STATES.get(str(item.get("state")), CI_UNKNOWN) for item in statuses])
    url = next((str(item.get("url") or "") for item in statuses), "")
    tests = ci_tests.bitbucket_tests(statuses) if state in (CI_SUCCEEDED, CI_FAILED) else None
    return CiResult("bitbucket", state, url, sha=head, tests=tests)


CI = CiProvider("bitbucket", "Bitbucket", STATES, read_branch=read_branch)

__all__ = ["CI"]
