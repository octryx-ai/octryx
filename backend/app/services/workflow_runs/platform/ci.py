"""Provider-neutral CI status of the run's branch: ``succeeded`` | ``failed`` | ``running`` | ``unknown``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....time_utils import utc_now
from ...repository_identity import parse_repository
from ...workflow_checks.test_output import ParsedTests
from . import ci_tests
from .availability import installed
from .ci_states import CI_FAILED, CI_RUNNING, CI_SUCCEEDED, CI_UNKNOWN, build_server, ci_providers
from .dispatch import dispatch_tool

NO_BUILD_SERVER = "no build server provider is installed"


@dataclass(slots=True)
class CiResult:
    provider: str
    state: str
    url: str = ""
    reason: str = ""
    tests: ParsedTests | None = None

    sha: str = ""
    build: str = ""
    no_build: bool = False
    access_error: bool | None = None  # Only a successful read clears a previous access error.

    def to_dict(self) -> dict[str, Any]:
        return {"provider": self.provider, "state": self.state, "url": self.url, "reason": self.reason,
                "tests": {test_id: value["outcome"] for test_id, value in self.tests.results.items()}
                if self.tests else {}, "sha": self.sha, "build": self.build, "at": utc_now().isoformat()}


def head_sha(run: WorkflowRun) -> str:
    return str(dict(run.context or {}).get("head_sha") or "")


def aggregate(states: list[str]) -> str:
    if not states:
        return CI_RUNNING
    if CI_FAILED in states:
        return CI_FAILED
    if CI_RUNNING in states:
        return CI_RUNNING
    return CI_SUCCEEDED if set(states) == {CI_SUCCEEDED} else CI_UNKNOWN


def jenkins_tests(report: dict[str, Any]) -> ParsedTests:
    return ci_tests.jenkins_report(report)


async def _job(db: AsyncSession, run: WorkflowRun, job: str, *, queue_url: str = "",
               build_number: str = "") -> CiResult:
    from . import deploy

    server = build_server()
    if server is None:
        return CiResult("none", CI_UNKNOWN, reason=NO_BUILD_SERVER)
    client = await deploy.jenkins_client(db, run)
    if client is None:
        return CiResult(server.key, CI_UNKNOWN, reason=f"no {server.label} connection serves this Workspace")
    if queue_url:
        return await _deploy_build(client, job, queue_url, build_number)
    return await server.read_job(client, job, head_sha(run))


async def _deploy_build(client: Any, job: str, queue_url: str, build_number: str = "") -> CiResult:
    server = build_server()
    if server is None:
        return CiResult("none", CI_UNKNOWN, reason=NO_BUILD_SERVER)
    return await server.read_deploy(client, job, queue_url, build_number)


async def _native(db: AsyncSession, run: WorkflowRun, workflow: str = "") -> CiResult:
    ref = parse_repository(run.repository)
    if ref is None or not run.branch:
        return CiResult("none", CI_UNKNOWN, reason="the run has no repository and branch to ask CI about")
    if not installed(ref.provider):
        return CiResult("none", CI_UNKNOWN, reason="the run's repository provider is not installed", sha=head_sha(run))
    provider = ci_providers().get(ref.provider)
    if provider is None or provider.read_branch is None:
        return CiResult("none", CI_UNKNOWN, reason="the run's repository provider reports no CI", sha=head_sha(run))
    return await provider.read_branch(db, run, ref, workflow, dispatch_tool)


async def read_ci_status(db: AsyncSession, run: WorkflowRun, params: dict[str, Any]) -> CiResult:
    job = str(params.get("job") or "").strip()
    try:
        if job:
            if params.get("unpinned"):
                return await _job(db, run, job, queue_url=str(params.get("queue_url") or ""),
                                  build_number=str(params.get("build_number") or ""))
            return await _job(db, run, job)
        return await _native(db, run, str(params.get("workflow") or "").strip())
    except Exception as error:  # an unreachable CI is an unknown state, recorded with its reason
        server = build_server() if job else None
        return CiResult(server.key if server else "native", CI_UNKNOWN,
                        reason=f"{type(error).__name__}: {error}"[:300], sha=head_sha(run))


def record_ci(run: WorkflowRun, result: CiResult) -> None:
    context = dict(run.context or {})
    context["ci"] = result.to_dict()
    if result.build and isinstance(context.get("deploy"), dict) and not context["deploy"].get("build_number"):
        context["deploy"] = {**context["deploy"], "build_number": result.build}
    run.context = context
    if result.tests is not None and (result.tests.results or result.tests.unresolved):
        from ..test_runs import record_test_run

        record_test_run(run, {"source": "ci", "all_green": result.state == CI_SUCCEEDED, **result.tests.fields(),
                              "sha": result.sha})


async def ci_status(db: AsyncSession, run: WorkflowRun, params: dict[str, Any]) -> CiResult:
    result = await read_ci_status(db, run, params)
    record_ci(run, result)
    return result


__all__ = ["CI_FAILED", "CI_RUNNING", "CI_SUCCEEDED", "CI_UNKNOWN", "CiResult", "aggregate", "ci_status", "head_sha",
           "jenkins_tests", "read_ci_status", "record_ci"]
