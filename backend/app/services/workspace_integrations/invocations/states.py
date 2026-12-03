"""An invocation's explicit state, read from the run, Action run or turn it started."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, DeviceJobApproval, Message, TaskRun, WorkflowRun
from ....models.integration import Invocation
from ...devices.run_trace import device_answer_key
from ...workflow_runs import states as run_states

QUEUED = "queued"
RUNNING = "running"
NEEDS_APPROVAL = "needs_approval"
NEEDS_CONFIGURATION = "needs_configuration"
NEEDS_CLARIFICATION = "needs_clarification"
DENIED = "denied"
SUCCEEDED = "succeeded"
FAILED = "failed"
TERMINAL = frozenset({DENIED, SUCCEEDED, FAILED})

TARGET_WORKFLOW = "workflow"
TARGET_ACTION = "action"
TARGET_AGENT = "agent"
TARGET_KINDS = (TARGET_WORKFLOW, TARGET_ACTION, TARGET_AGENT)

_HUMAN_WAITS = frozenset({run_states.WAITING_APPROVAL, run_states.WAITING_TOOL_APPROVAL,
                          run_states.WAITING_CONFIRMATION, run_states.WAITING_REVIEW,
                          run_states.WAITING_FUNCTIONAL_ACCEPTANCE, run_states.WAITING_REPLY})
_TASK_STATES = {"pending": QUEUED, "queued": QUEUED, "running": RUNNING, "success": SUCCEEDED, "error": FAILED,
                "skipped": FAILED, "cancelled": FAILED}
_JOB_QUEUED = frozenset({"waiting_runner", "offered"})
_JOB_FAILED = frozenset({"rejected", "failed", "device_lost"})


def _workflow_state(run: WorkflowRun) -> tuple[str, dict | None]:
    if run.status == run_states.STATUS_COMPLETED:
        return SUCCEEDED, None
    if run.status in (run_states.STATUS_FAILED, run_states.STATUS_STOPPED):
        return FAILED, {"code": f"run_{run.status}", "message": str(run.last_error or run.status)[:500]}
    if run.status == run_states.STATUS_PAUSED:
        return NEEDS_CONFIGURATION, {"code": "run_paused", "message": str(run.pause_reason or "paused")[:500]}
    if run.status == run_states.STATUS_WAITING and run.waiting_kind in _HUMAN_WAITS:
        return NEEDS_APPROVAL, {"code": str(run.waiting_kind), "message": "A person in the Workspace decides."}
    return RUNNING, None


def _workflow_result(run: WorkflowRun) -> dict[str, Any]:
    context = dict(run.context or {})
    return {"workflow_run_id": run.id, "outcome": run.outcome, "outputs": context.get("outputs") or {},
            "pull_request": run.pull_request or None, "session_id": None}


def _task_state(task_run: TaskRun) -> tuple[str, dict | None]:
    state = _TASK_STATES.get(str(task_run.status or ""), RUNNING)
    reason = {"code": f"action_{task_run.status}", "message": str(task_run.error or task_run.status)[:500]} \
        if state == FAILED else None
    return state, reason


def _task_result(task_run: TaskRun) -> dict[str, Any]:
    output = task_run.output if isinstance(task_run.output, dict) else {}
    return {"task_run_id": task_run.id, "answer": output.get("response"), "session_id": task_run.session_id}


async def _answer(db: AsyncSession, job: DeviceJob) -> str | None:
    message = (await db.execute(select(Message).where(
        Message.session_id == job.session_id, Message.idempotency_key == device_answer_key(job)))).scalars().first()
    return str(message.content) if message is not None else None


async def _waits_for_approval(db: AsyncSession, job_id: str) -> bool:
    pending = await db.execute(select(DeviceJobApproval.id).where(DeviceJobApproval.job_id == job_id,
                                                                  DeviceJobApproval.status == "pending").limit(1))
    return pending.scalar_one_or_none() is not None


async def _turn_state(db: AsyncSession, job: DeviceJob) -> tuple[str, dict | None, dict[str, Any]]:
    result = {"session_id": job.session_id, "answer": None}
    if job.status in _JOB_QUEUED:
        return QUEUED, None, result
    if job.status in _JOB_FAILED:
        return FAILED, {"code": f"turn_{job.status}", "message": str(job.status_reason or job.status)}, result
    if await _waits_for_approval(db, job.id):
        return NEEDS_APPROVAL, {"code": "awaiting_approval", "message": "A person in the Workspace decides."}, result
    if job.status == "running":
        return RUNNING, None, result
    if job.turn_state == "cancelled":
        return FAILED, {"code": "turn_cancelled", "message": str(job.status_reason or "The turn was stopped.")}, result
    result["answer"] = await _answer(db, job)
    if result["answer"] is None:
        # Past running, the linked turn is over: an idle or closed job without its answer ended without one.
        return FAILED, {"code": "turn_ended_without_answer", "message": "The turn ended without an answer."}, result
    return SUCCEEDED, None, result


async def observed_state(db: AsyncSession, invocation: Invocation) -> tuple[str, dict | None, dict | None]:
    if invocation.status in TERMINAL:
        return invocation.status, invocation.reason, invocation.result
    if invocation.workflow_run_id:
        run = await db.get(WorkflowRun, invocation.workflow_run_id)
        if run is not None:
            state, reason = _workflow_state(run)
            return state, reason, _workflow_result(run)
    if invocation.task_run_id:
        task_run = await db.get(TaskRun, invocation.task_run_id)
        if task_run is not None:
            state, reason = _task_state(task_run)
            return state, reason, _task_result(task_run)
    if invocation.device_job_id:
        job = await db.get(DeviceJob, invocation.device_job_id)
        if job is not None:
            return await _turn_state(db, job)
    return invocation.status, invocation.reason, invocation.result


__all__ = [
    "DENIED", "FAILED", "NEEDS_APPROVAL", "NEEDS_CLARIFICATION", "NEEDS_CONFIGURATION", "QUEUED", "RUNNING",
    "SUCCEEDED", "TARGET_ACTION", "TARGET_AGENT", "TARGET_KINDS", "TARGET_WORKFLOW", "TERMINAL", "observed_state",
]
