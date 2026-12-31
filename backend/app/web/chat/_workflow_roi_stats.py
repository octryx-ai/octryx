"""A thread's usage against earlier sessions of the same workflow."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session as AgentSession
from ._workflow_roi_metrics import SessionUsageMetrics, load_metrics_by_session_id, load_quality_summary

__all__ = ["build_workflow_roi_stats"]

BASELINE_SESSION_LIMIT = 20
BASELINE_SCAN_LIMIT = 250


@dataclass(frozen=True)
class WorkflowIdentity:
    workflow_id: str
    workflow_class: str
    project_id: str | None

    @property
    def has_identity(self) -> bool:
        return bool(self.workflow_id or self.workflow_class)


def _workflow_identity(session: AgentSession) -> WorkflowIdentity:
    metadata = session.metadata_ if isinstance(session.metadata_, dict) else {}
    contract, routing, resolution = (
        metadata[key] if isinstance(metadata.get(key), dict) else {}
        for key in ("workflow_contract", "workflow_routing", "workflow_routing_policy_resolution")
    )
    return WorkflowIdentity(
        workflow_id=_first_text(
            contract.get("workflow_id"),
            metadata.get("expected_workflow_id"),
            routing.get("workflow_id"),
            resolution.get("workflow_id"),
        ),
        workflow_class=_first_text(
            contract.get("workflow_class"),
            metadata.get("workflow_class"),
            routing.get("workflow_class"),
            resolution.get("workflow_class"),
        ),
        project_id=session.project_id,
    )


async def build_workflow_roi_stats(
    db: AsyncSession,
    *,
    session_ids: list[str],
    current_metrics: dict[str, Any],
) -> dict[str, Any] | None:
    identity = await _current_identity(db, session_ids)
    if identity is None:
        return None
    current = SessionUsageMetrics(
        input_tokens=int(current_metrics.get("input_tokens") or 0),
        output_tokens=int(current_metrics.get("output_tokens") or 0),
        total_cost=float(current_metrics.get("total_cost") or 0),
        llm_request_count=int(current_metrics.get("llm_request_count") or 0),
        tool_call_count=int(current_metrics.get("tool_call_count") or 0),
        turn_trace_count=int(current_metrics.get("turn_trace_count") or 0),
    )
    baseline_session_ids = await _baseline_session_ids(db, identity=identity, excluded_session_ids=set(session_ids))
    baseline_metrics = await load_metrics_by_session_id(db, baseline_session_ids)
    quality = await load_quality_summary(
        db, current_session_ids=session_ids, baseline_session_ids=baseline_session_ids
    )
    return _serialize_roi(
        identity=identity, current=current, baseline_values=list(baseline_metrics.values()), quality=quality
    )


async def _current_identity(db: AsyncSession, session_ids: list[str]) -> WorkflowIdentity | None:
    if not session_ids:
        return None
    query = select(AgentSession).where(AgentSession.id.in_(session_ids))
    sessions = (
        await db.execute(query.order_by(AgentSession.started_at.desc(), AgentSession.id.desc()))
    ).scalars().all()
    return next((identity for identity in map(_workflow_identity, sessions) if identity.has_identity), None)


async def _baseline_session_ids(
    db: AsyncSession,
    *,
    identity: WorkflowIdentity,
    excluded_session_ids: set[str],
) -> list[str]:
    filters = [AgentSession.id.not_in(excluded_session_ids)]
    if identity.project_id:
        filters.append(AgentSession.project_id == identity.project_id)
    sessions = (
        await db.execute(
            select(AgentSession)
            .where(*filters)
            .order_by(AgentSession.started_at.desc(), AgentSession.id.desc())
            .limit(BASELINE_SCAN_LIMIT)
        )
    ).scalars().all()
    matches = [session.id for session in sessions if _same_workflow(identity, _workflow_identity(session))]
    return matches[:BASELINE_SESSION_LIMIT]


def _serialize_roi(
    *,
    identity: WorkflowIdentity,
    current: SessionUsageMetrics,
    baseline_values: list[SessionUsageMetrics],
    quality: dict[str, Any],
) -> dict[str, Any]:
    baseline = _average_metrics(baseline_values)
    return {
        "status": "baseline_available" if baseline_values else "insufficient_baseline",
        "workflow_id": identity.workflow_id,
        "workflow_class": identity.workflow_class,
        "baseline_sample_count": len(baseline_values),
        "current": _serialize_metrics(current),
        "baseline": _serialize_metrics(baseline),
        "savings": {
            "token_delta": baseline.total_tokens - current.total_tokens,
            "token_reduction_percent": _reduction_percent(baseline.total_tokens, current.total_tokens),
            "cost_delta": baseline.total_cost - current.total_cost,
            "cost_reduction_percent": _reduction_percent(baseline.total_cost, current.total_cost),
            "llm_request_delta": baseline.llm_request_count - current.llm_request_count,
            "tool_call_delta": baseline.tool_call_count - current.tool_call_count,
        },
        "quality": quality,
    }


def _average_metrics(values: list[SessionUsageMetrics]) -> SessionUsageMetrics:
    if not values:
        return SessionUsageMetrics()
    sample_count = len(values)
    return SessionUsageMetrics(
        input_tokens=_round_metric(sum(item.input_tokens for item in values) / sample_count),
        output_tokens=_round_metric(sum(item.output_tokens for item in values) / sample_count),
        total_cost=sum(item.total_cost for item in values) / sample_count,
        llm_request_count=_round_metric(sum(item.llm_request_count for item in values) / sample_count),
        tool_call_count=_round_metric(sum(item.tool_call_count for item in values) / sample_count),
        turn_trace_count=_round_metric(sum(item.turn_trace_count for item in values) / sample_count),
    )


def _serialize_metrics(metrics: SessionUsageMetrics) -> dict[str, Any]:
    return {
        "input_tokens": metrics.input_tokens,
        "output_tokens": metrics.output_tokens,
        "total_tokens": metrics.total_tokens,
        "total_cost": metrics.total_cost,
        "llm_request_count": metrics.llm_request_count,
        "tool_call_count": metrics.tool_call_count,
        "deterministic_step_count": metrics.deterministic_step_count,
    }


def _same_workflow(left: WorkflowIdentity, right: WorkflowIdentity) -> bool:
    if left.workflow_id and right.workflow_id:
        return left.workflow_id == right.workflow_id
    if left.workflow_class and right.workflow_class:
        return left.workflow_class == right.workflow_class
    return False


def _reduction_percent(baseline_value: float, current_value: float) -> float:
    if baseline_value <= 0:
        return 0.0
    return (baseline_value - current_value) / baseline_value


def _round_metric(value: float) -> int:
    return int(value + 0.5)


def _first_text(*values: Any) -> str:
    return next((text for value in values if (text := str(value or "").strip())), "")
