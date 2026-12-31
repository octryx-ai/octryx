"""The build server of the deploy job and the CI job on a Workspace's Jenkins connection."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from . import ci_tests
from .ci import CiResult
from .ci_states import CI_FAILED, CI_RUNNING, CI_SUCCEEDED, CI_UNKNOWN, CiProvider

STATES = {"passed": CI_SUCCEEDED, "failed": CI_FAILED, "unstable": CI_FAILED, "running": CI_RUNNING,
          "cancelled": CI_FAILED}


async def connect(db: AsyncSession, run: WorkflowRun) -> Any | None:
    from ...jenkins_client import JenkinsClient, JenkinsRuntimeConfig
    from ...named_connections.service_connection import service_connection

    found = await service_connection(db, "jenkins", run.project_id)
    if found is None:
        return None
    _connection, config = found
    return JenkinsClient(JenkinsRuntimeConfig(base_url=str(config.get("jenkins_url") or ""),
                                              username=config.get("jenkins_username"),
                                              token=config.get("jenkins_token")))


async def read_job(client: Any, job: str, head: str) -> CiResult:
    builds = await client.list_builds(job, limit=20 if head else 1)
    if head:
        builds = [build for build in builds if str(build.get("commit") or "") == head]
        if not builds:
            return CiResult("jenkins", CI_RUNNING, reason=f"job '{job}' has no build of {head[:12]} yet", sha=head)
    if not builds:
        return CiResult("jenkins", CI_UNKNOWN, reason=f"job '{job}' has no build")
    build = builds[0]
    result = CiResult("jenkins", STATES.get(str(build.get("status")), CI_UNKNOWN), str(build.get("build_url") or ""),
                      sha=head)
    if result.state in (CI_SUCCEEDED, CI_FAILED):
        try:
            result.tests = ci_tests.jenkins_report(await client.get_test_report(job, build["build_number"]))
        except Exception:  # a build without a test report still has its result
            result.tests = None
    return result


async def read_deploy(client: Any, job: str, queue_url: str, build_number: str = "") -> CiResult:
    # Resolved once: Jenkins forgets a queue item minutes after it left the queue.
    number = build_number or await client.queued_build_number(queue_url)
    if number is None:
        return CiResult("jenkins", CI_RUNNING, reason=f"job '{job}' has not started the queued deploy yet")
    build = await client.get_build_status(job, number)
    return CiResult("jenkins", STATES.get(str(build.get("status")), CI_UNKNOWN), str(build.get("build_url") or ""),
                    build=str(number))


CI = CiProvider("jenkins", "Jenkins", STATES, connect=connect, read_job=read_job, read_deploy=read_deploy)

__all__ = ["CI"]
