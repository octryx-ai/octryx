"""Coordinator state contracts per coordinator mode: direct and child sessions."""

from __future__ import annotations

from typing import Any

from ..models import Session
from ..schemas.operations.coordinator import CoordinatorMode, CoordinatorStateContract
from .session_contracts.child_limits import (
    STATE_CANCELLED,
    STATE_FAILED,
    STATE_FINISHED,
    STATE_NEEDS_CONFIGURATION,
    STATE_QUEUED,
    STATE_REFUSED,
    STATE_RUNNING,
    STATE_STARTING,
)
from .session_contracts.child_tasks import child_task
from .session_contracts.run_state import get_session_run_completion_reason, get_session_run_status

_TERMINAL_CHILD_STATES = frozenset({STATE_FINISHED, STATE_FAILED, STATE_REFUSED, STATE_NEEDS_CONFIGURATION,
                                    STATE_CANCELLED})


def coordinator_state_contract(
    root_session: Session, *, children: list[Session], child_session_ids: list[Any]
) -> CoordinatorStateContract:
    session_ids = _normalize_ids(child_session_ids)
    if children:
        return _child_sessions_contract(root_session, children=children, child_session_ids=session_ids)
    contract = _direct_contract(root_session, session_ids)
    mode = _determine_metadata_mode(root_session)
    if mode == "deterministic_workflow":
        return contract.model_copy(update={"coordinator_mode": mode})
    return contract


def _normalize_ids(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for value in values:
        item = str(value or "").strip()
        if not item or item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


def _session_run_status(session: Session) -> str:
    explicit = get_session_run_status(session)
    if explicit:
        return explicit
    status = str(session.status or "").strip().lower()
    if status == "running":
        return "in_progress"
    if status == "pending_approval":
        return "awaiting_approval"
    if status == "awaiting_subagents":
        return "awaiting_subagents"
    if status == "completed":
        return "completed"
    if status == "error":
        return "failed"
    if status == "stopped":
        return "stopped"
    return ""


def _session_run_completion_reason(session: Session) -> str | None:
    reason = get_session_run_completion_reason(session)
    return reason or None


def _direct_contract(root_session: Session, child_session_ids: list[str]) -> CoordinatorStateContract:
    session_status = str(root_session.status or "").strip().lower() or "unknown"
    run_status = _session_run_status(root_session)
    active_run = session_status in {"running", "pending_approval", "awaiting_subagents"} or run_status in {
        "in_progress",
        "awaiting_approval",
        "awaiting_subagents",
    }
    aggregate_status = session_status if session_status != "running" else "in_progress"
    return CoordinatorStateContract(
        root_session_id=root_session.id,
        coordinator_mode="direct",
        aggregate_status=aggregate_status,
        session_status=session_status,
        run_status=run_status,
        run_completion_reason=_session_run_completion_reason(root_session),
        child_session_ids=child_session_ids,
        synthesis_ready=True,
        can_stop=active_run,
    )


def _determine_metadata_mode(root_session: Session) -> CoordinatorMode:
    metadata = dict(root_session.metadata_ or {})
    if metadata.get("workflow_contract") or metadata.get("workflow_id"):
        return "deterministic_workflow"
    return "unknown"


def _child_sessions_contract(
    root_session: Session,
    *,
    children: list[Session],
    child_session_ids: list[str],
) -> CoordinatorStateContract:
    states = [str((child_task(child) or {}).get("state") or "") for child in children]
    terminal = [state in _TERMINAL_CHILD_STATES for state in states]
    all_terminal = bool(states) and all(terminal)
    failed = sum(1 for state in states if state in (STATE_FAILED, STATE_REFUSED, STATE_NEEDS_CONFIGURATION))
    cancelled = states.count(STATE_CANCELLED)
    if STATE_RUNNING in states or STATE_STARTING in states:
        aggregate_status = "children_in_progress"
    elif STATE_QUEUED in states:
        aggregate_status = "children_queued"
    elif all_terminal and cancelled == len(states):
        aggregate_status = "cancelled"
    elif all_terminal:
        aggregate_status = "completed_with_failures" if failed else "ready_to_continue"
    else:
        aggregate_status = "unknown"
    return CoordinatorStateContract(
        root_session_id=root_session.id,
        coordinator_mode="child_sessions",
        aggregate_status=aggregate_status,
        session_status=str(root_session.status or "").strip().lower() or "unknown",
        run_status=_session_run_status(root_session),
        run_completion_reason=_session_run_completion_reason(root_session),
        child_session_ids=child_session_ids,
        progress_counts={
            "total_children": len(states),
            "completed_children": states.count(STATE_FINISHED),
            "failed_children": failed,
            "running_children": states.count(STATE_RUNNING),
            "queued_children": states.count(STATE_QUEUED),
            "cancelled_children": cancelled,
            "terminal_children": sum(terminal),
        },
        progress_ratio=sum(terminal) / len(states) if states else None,
        synthesis_ready=all_terminal and cancelled < len(states),
        can_stop=not all_terminal,
    )
