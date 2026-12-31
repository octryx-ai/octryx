"""The run status a chat client sees, from the session's own state and its linked task run."""

from ...models import Session as AgentSession
from ...models import TaskRun
from ...services.session.run_state import infer_completion_reason_from_content
from ...services.session.turn_tasks import effective_session_status
from ...services.session_contracts.run_state import (
    RUN_STATUS_AWAITING_APPROVAL,
    RUN_STATUS_AWAITING_SUBAGENTS,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_FAILED,
    RUN_STATUS_IN_PROGRESS,
    RUN_STATUS_STOPPED,
    get_session_run_completion_reason,
    get_session_run_status,
)

__all__ = [
    "effective_session_run_completion_reason",
    "effective_session_run_status",
    "session_status_for_chat",
    "session_stop_reason",
]

_LIVE_STATUS = {
    "running": RUN_STATUS_IN_PROGRESS,
    "pending_approval": RUN_STATUS_AWAITING_APPROVAL,
    "awaiting_subagents": RUN_STATUS_AWAITING_SUBAGENTS,
}
_TASK_STATUS = {
    "queued": RUN_STATUS_IN_PROGRESS,
    "pending": RUN_STATUS_IN_PROGRESS,
    "running": RUN_STATUS_IN_PROGRESS,
    "success": RUN_STATUS_COMPLETED,
    "cancelled": RUN_STATUS_STOPPED,
    "canceled": RUN_STATUS_STOPPED,
    "stopped": RUN_STATUS_STOPPED,
    "error": RUN_STATUS_FAILED,
    "failed": RUN_STATUS_FAILED,
}
_ENDED_STATUS = {
    "error": RUN_STATUS_FAILED,
    "stopped": RUN_STATUS_STOPPED,
    "completed": RUN_STATUS_COMPLETED,
}


def session_stop_reason(session: AgentSession) -> str | None:
    reason = (session.metadata_ or {}).get("last_stop_reason")
    return str(reason) if reason else None


def effective_session_run_status(
    session: AgentSession,
    *,
    task_run: TaskRun | None = None,
    fallback_content: str | None = None,
) -> str:
    explicit_status = get_session_run_status(session)
    if explicit_status:
        return explicit_status
    session_status = effective_session_status(session)
    if session_status in _LIVE_STATUS:
        return _LIVE_STATUS[session_status]
    task_status = str(task_run.status or "").strip().lower() if task_run else ""
    if task_status in _TASK_STATUS:
        return _TASK_STATUS[task_status]
    if session_stop_reason(session) == "user_cancelled":
        return RUN_STATUS_STOPPED
    if session_status in _ENDED_STATUS:
        return _ENDED_STATUS[session_status]
    return RUN_STATUS_COMPLETED if fallback_content is not None else ""


def effective_session_run_completion_reason(
    session: AgentSession,
    *,
    task_run: TaskRun | None = None,
    fallback_content: str | None = None,
) -> str:
    explicit_reason = get_session_run_completion_reason(session)
    if explicit_reason:
        return explicit_reason

    run_status = effective_session_run_status(session, task_run=task_run, fallback_content=fallback_content)
    if run_status == RUN_STATUS_AWAITING_APPROVAL:
        return "approval_required"
    if run_status == RUN_STATUS_AWAITING_SUBAGENTS:
        return "waiting_for_sub_agents"
    if run_status == RUN_STATUS_STOPPED and session_stop_reason(session) == "user_cancelled":
        return "user_cancelled"
    if run_status == RUN_STATUS_FAILED:
        return "error"
    if fallback_content is not None:
        return infer_completion_reason_from_content(fallback_content)
    return ""


def session_status_for_chat(session: AgentSession, task_run: TaskRun | None = None) -> str:
    session_status = effective_session_status(session)
    if session_status == "archived":
        return "archived"
    if get_session_run_status(session) == RUN_STATUS_STOPPED or session_stop_reason(session) == "user_cancelled":
        return "stopped"
    if task_run and task_run.status:
        return "completed" if task_run.status == "success" else task_run.status
    return session_status
