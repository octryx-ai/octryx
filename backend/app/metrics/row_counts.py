"""What a written row counts, by its table: each handler reads the row at the flush and returns what to count on
commit."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import inspect

from . import attribution, knowledge_metrics, live_state, maintenance_metrics, workflow_metrics
from .agent_series import (
    APPROVAL_WAIT,
    APPROVALS_DECIDED,
    APPROVALS_REQUESTED,
    RUN_DURATION,
    RUNS_FINISHED,
    RUNS_STARTED,
    SESSIONS,
    TOOL_CALLS,
    TOOL_DURATION,
    TURNS,
)
from .metric_types import elapsed_seconds
from .usage import ENGINE_GOVERNED, session_workspace, usage_inserted

FINISHED_RUN_STATUSES = frozenset({"completed", "stopped", "failed"})


def _tool_context(session: Any, row: Any) -> tuple[dict[str, str], str]:
    context = dict(attribution.current() or {})
    if context.get("run"):
        context = {**live_state.run_details(context["run"]), **context}
    else:
        context.update(live_state.run_context(row.session_id) or {})
    if not context.get("workspace"):
        context["workspace"] = session_workspace(session, row) or ""
    return context, live_state.ENGINE_OF_SESSION.get(str(row.session_id or "")) or ENGINE_GOVERNED


def approval_decided(approval: Any) -> Callable[[], None]:
    status, wait = str(approval.status or "unknown"), elapsed_seconds(approval.created_at, approval.resolved_at)
    approval_id = approval.id

    def count() -> None:
        live_state.approval_decided(approval_id, status)
        APPROVALS_DECIDED.inc(status=status)
        if wait is not None:
            APPROVAL_WAIT.observe(wait, status=status)

    return count


def _changed_to(row: Any, attribute: str) -> Any:
    history = inspect(row).attrs[attribute].history
    return history.added[0] if history.added and history.deleted != history.added else None


def _tool_call_inserted(session: Any, row: Any) -> Callable[[], None]:
    tool, status, duration = row.tool_name, row.status or "success", row.duration_ms
    lookup = knowledge_metrics.tool_call(row, *_tool_context(session, row))

    def count() -> None:
        TOOL_CALLS.inc(tool=tool, status=status)
        if duration is not None:
            TOOL_DURATION.observe(duration / 1000, tool=tool)
        if lookup is not None:
            lookup()

    return count


def inserted(session: Any, row: Any, table: str) -> Callable[[], None] | None:
    if table == "usage_events":
        return usage_inserted(session, row)
    if table == "workflow_run_events":
        return workflow_metrics.run_event(session, row)
    if table == "device_jobs":
        return workflow_metrics.device_job_written(row, new=True)
    if table == "tool_calls":
        return _tool_call_inserted(session, row)
    if table == "turn_trace_summaries":
        agent, outcome = row.agent_label, row.outcome
        return lambda: TURNS.inc(agent=agent, outcome=outcome)
    if table == "sessions":
        labels = {"agent_type": row.agent_type or "diagnosis", "origin": row.origin or "chat",
                  "kind": "sub_agent" if row.parent_session_id else "main"}
        return lambda: SESSIONS.inc(**labels)
    if table == "approvals":
        source = "session" if row.session_id else "task_run" if row.task_run_id else "review"
        return lambda: APPROVALS_REQUESTED.inc(source=source)
    if table == "workflow_runs":
        workflow_metrics.remember_run(row)
        workflow, workspace = row.workflow_key, row.project_id or "none"
        return lambda: RUNS_STARTED.inc(workflow=workflow, workspace=workspace)
    return None


def updated(session: Any, row: Any, table: str) -> Callable[[], None] | None:
    if table == "tool_calls":
        # A gateway request and its result can arrive in separate transactions.
        history = inspect(row).attrs.status.history
        if ("requested" in history.deleted and row.status != "requested"
                and row.tool_name not in knowledge_metrics.NATIVE_WEB_TOOLS):
            return knowledge_metrics.tool_call(row, *_tool_context(session, row))
        return None
    if table == "device_jobs":
        return workflow_metrics.device_job_written(row, new=False)
    if table != "workflow_runs":
        return None
    workflow_metrics.remember_run(row)
    status = _changed_to(row, "status")
    if status not in FINISHED_RUN_STATUSES:
        return None
    workflow, workspace, run_id = row.workflow_key, row.project_id or "none", str(row.id)
    seconds = elapsed_seconds(row.created_at, row.completed_at or row.updated_at)
    phase_left = workflow_metrics.run_finished(row, status)
    by_class = maintenance_metrics.run_finished(row, seconds)

    def count() -> None:
        RUNS_FINISHED.inc(workflow=workflow, workspace=workspace, status=status)
        if seconds is not None:
            RUN_DURATION.observe(seconds, workflow=workflow, status=status)
        if phase_left is not None:
            phase_left()
        by_class()
        workflow_metrics.forget_run(run_id)

    return count
