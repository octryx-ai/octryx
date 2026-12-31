"""Agent metrics for Prometheus and Grafana: every counter and histogram of what agents do (``octryx_*``), rendered for
``/metrics``. The rows are counted below the database package, by :mod:`app.metrics.hook`."""

from __future__ import annotations

from collections.abc import Callable

from ...metrics import (
    agent_series,
    check_proposal_metrics,
    correction_metrics,
    hands_on_metrics,
    knowledge_metrics,
    live_state,
    platform_metrics,
    review_bot_metrics,
    token_metrics,
)
from ...metrics.agent_series import (
    APPROVAL_SECONDS,
    APPROVAL_WAIT,
    APPROVALS_DECIDED,
    APPROVALS_REQUESTED,
    ATTRIBUTED_SERIES,
    LLM_COST,
    LLM_REQUESTS,
    LLM_SECONDS,
    LLM_SECONDS_METRIC,
    LLM_TOKENS,
    LLM_USAGE_EVENTS,
    RUN_DURATION,
    RUN_SECONDS,
    RUNS_FINISHED,
    RUNS_STARTED,
    SEAT_USAGE_LIST_USD,
    SEAT_USAGE_UNPRICED,
    SESSIONS,
    TOOL_CALLS,
    TOOL_DURATION,
    TOOL_SECONDS,
    TURNS,
    UNATTRIBUTED,
)
from ...metrics.hook import install, on_commit
from ...metrics.metric_types import OTHER, Metric
from ...metrics.row_counts import FINISHED_RUN_STATUSES, approval_decided
from ...metrics.usage import (
    ENGINE_CHAIN_DISPATCH_OWNER,
    ENGINE_CLAUDE_CODE,
    ENGINE_CODEX,
    ENGINE_GOVERNED,
    REVIEW_DISPATCH_OWNER,
    ROLE_ENGINE_CHAIN,
    ROLE_NONE,
    ROLE_REVIEW,
    ROLE_SPEC,
    ROLE_WORK,
    ROUTE_ENGINE_CHAIN,
    ROUTE_GATEWAY,
    ROUTE_GOVERNED,
    ROUTE_REVIEW,
    SEAT_COST_SOURCE,
    SPEC_WORKFLOWS,
    record_llm_request,
    seat_call,
    seat_pseudonym,
    usage_attribution,
    usage_engine,
    usage_route,
    usage_run,
)
from . import maintenance_metrics, run_quality_metrics, workflow_metrics

METRICS: tuple[Metric, ...] = (*agent_series.METRICS,
                               *workflow_metrics.METRICS, *platform_metrics.METRICS, *knowledge_metrics.METRICS,
                               *review_bot_metrics.METRICS, *maintenance_metrics.METRICS, *hands_on_metrics.METRICS,
                               *token_metrics.METRICS,*run_quality_metrics.METRICS,
                               *correction_metrics.METRICS, *check_proposal_metrics.METRICS)


def reset() -> None:
    for metric in METRICS:
        metric.series.clear()
    workflow_metrics.reset()
    run_quality_metrics.reset()
    platform_metrics.reset()
    knowledge_metrics.reset()
    review_bot_metrics.reset()
    hands_on_metrics.reset()
    check_proposal_metrics.reset()
    maintenance_metrics.reset()
    token_metrics.reset()
    correction_metrics.reset()
    live_state.reset()


def _workspace_renamer(metric: Metric) -> Callable[[tuple[str, ...]], tuple[str, ...]]:
    if "workspace" not in metric.labels:
        return lambda key: key
    index = metric.labels.index("workspace")

    def rename(key: tuple[str, ...]) -> tuple[str, ...]:
        value = key[index]
        name = value if value in ("none", OTHER, "unknown") else live_state.workspace_name(value)
        return (*key[:index], name, *key[index + 1:])

    return rename


def render() -> list[str]:
    lines: list[str] = []
    for metric in METRICS:
        lines.extend(metric.render(_workspace_renamer(metric)))
    return lines + live_state.render()


__all__ = [
    "APPROVALS_DECIDED", "APPROVALS_REQUESTED", "APPROVAL_SECONDS", "APPROVAL_WAIT", "ATTRIBUTED_SERIES",
    "ENGINE_CHAIN_DISPATCH_OWNER", "ENGINE_CLAUDE_CODE", "ENGINE_CODEX", "ENGINE_GOVERNED", "FINISHED_RUN_STATUSES",
    "LLM_COST", "LLM_REQUESTS", "LLM_SECONDS", "LLM_SECONDS_METRIC", "LLM_TOKENS", "LLM_USAGE_EVENTS", "METRICS",
    "REVIEW_DISPATCH_OWNER", "ROLE_ENGINE_CHAIN", "ROLE_NONE", "ROLE_REVIEW", "ROLE_SPEC", "ROLE_WORK",
    "ROUTE_ENGINE_CHAIN", "ROUTE_GATEWAY", "ROUTE_GOVERNED", "ROUTE_REVIEW", "RUNS_FINISHED", "RUNS_STARTED",
    "RUN_DURATION", "RUN_SECONDS", "SEAT_COST_SOURCE", "SEAT_USAGE_LIST_USD", "SEAT_USAGE_UNPRICED", "SESSIONS",
    "SPEC_WORKFLOWS", "TOOL_CALLS", "TOOL_DURATION", "TOOL_SECONDS", "TURNS", "UNATTRIBUTED", "approval_decided",
    "install", "on_commit", "record_llm_request", "render", "reset", "seat_call", "seat_pseudonym",
    "usage_attribution", "usage_engine", "usage_route", "usage_run",
]
