"""The optional deploy phase of Feature delivery: the Workspace's deploy job on its CI connection."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....time_utils import utc_now
from .dispatch import (
    CLASS_EXTERNAL,
    CLASS_NOT_CONFIGURED,
    CLASS_PERMISSION,
    CLASS_SAFETY,
    FAILED,
    SUCCEEDED,
    ToolOutcome,
    class_of_exception,
    requester_refusal,
)

DEPLOY_CONFIG_KEY = "deploy_job"


async def deploy_job(db: AsyncSession, run: WorkflowRun) -> str:
    from ...project.service import get_project_config

    config = await get_project_config(run.project_id, db) if run.project_id else {}
    return str(dict(config or {}).get(DEPLOY_CONFIG_KEY) or "").strip()[:200]


async def jenkins_client(db: AsyncSession, run: WorkflowRun) -> Any | None:
    # The installed build server's client on the Workspace's connection; its package builds it (``CiProvider``).
    from .ci_states import build_server

    server = build_server()
    return await server.connect(db, run) if server is not None else None


def _not_connected() -> str:
    from .ci_states import build_server

    server = build_server()
    return f"the Workspace has no deploy job on a {server.label if server is not None else 'build server'} connection"


async def configured(db: AsyncSession, run: WorkflowRun) -> tuple[ToolOutcome, str]:
    job = await deploy_job(db, run)
    if job and await jenkins_client(db, run) is not None:
        return ToolOutcome(SUCCEEDED, {"job": job}), "configured"
    return ToolOutcome(SUCCEEDED, {"job": None}), "not_configured"


async def run_deploy(db: AsyncSession, run: WorkflowRun, params: dict[str, Any]) -> ToolOutcome:
    from ...incident_response.safe_mode import is_blocked_by_safe_mode
    from ..deploy_four_eyes import CONTEXT_KEY, deploy_approval_refusal

    del params
    refused = await deploy_approval_refusal(db, run)
    if refused:
        return ToolOutcome(FAILED, reason=refused, failure_class=CLASS_SAFETY)
    job = await deploy_job(db, run)
    client = await jenkins_client(db, run) if job else None
    if client is None:
        return ToolOutcome(FAILED, reason=_not_connected(), failure_class=CLASS_NOT_CONFIGURED)
    held, _reason = await is_blocked_by_safe_mode(db, project_id=run.project_id)
    if held:  # recoverable: the approval stays unused for a retry after resume
        return ToolOutcome(FAILED, reason="an emergency stop holds new external work in this Workspace",
                           failure_class=CLASS_PERMISSION)
    if revoked := await requester_refusal(db, run):
        return revoked
    started = utc_now()
    try:
        result = await client.trigger_build(job)
    except Exception as error:  # an unreachable CI is a failed start, recorded with its reason
        return ToolOutcome(FAILED, reason=f"{type(error).__name__}: {error}"[:300],
                           failure_class=class_of_exception(error))
    if not result.get("queued") or not result.get("queue_url"):
        return ToolOutcome(FAILED, dict(result), "the deploy job was not queued with a queue item to watch",
                           failure_class=CLASS_EXTERNAL)
    approval_id = dict(dict(run.context or {}).get(CONTEXT_KEY) or {}).get("approval_id")
    run.context = {**dict(run.context or {}), "deploy": {"job": job, "queued_at": started.isoformat(),
                                                        "queue_url": result.get("queue_url"),
                                                        "approval_id": approval_id}}
    return ToolOutcome(SUCCEEDED, {"job": job, "queued": True})


__all__ = ["DEPLOY_CONFIG_KEY", "configured", "deploy_job", "jenkins_client", "run_deploy"]
