"""Workflow run and device job counters (:mod:`app.metrics.workflow_metrics`) with what devices report besides their
turns. The cause of a pause belongs to the workflow runs: this module hands it to the ORM hook's counts."""

from __future__ import annotations

from typing import Any

from ...metrics import workflow_metrics as row_metrics
from ...metrics.device_report_metrics import DEVICE_CHANGE_RETRIED, DEVICE_CHANGE_UNAVAILABLE, DEVICE_MCP_AUTH_CLEARED
from ...metrics.metric_types import Metric
from ...metrics.owner_facts import PAUSE_LABELS
from ...metrics.workflow_metrics import (
    DEVICE_BUSY_WAIT,
    DEVICE_DISCONNECTS,
    DEVICE_TURN_DURATION,
    DEVICE_TURN_SECONDS,
    DEVICE_TURNS,
    JOB_ENDS,
    MODEL_REFUSED,
    PAUSES_BY_CAUSE,
    PHASE_DURATION,
    PHASE_SECONDS,
    PHASE_TURNS,
    PIPELINE_REPORTS,
    REVIEW_FINDINGS,
    REVIEW_VERDICTS,
    RUN_EVENTS,
    RUN_MEMORY_LEARNED,
    RUN_MEMORY_USED,
    RUN_PAUSES,
    RUN_STOPS,
    SPEC_STUDIO,
    TURN_ENDS,
    TURN_RUNNING,
    WIP_PUSHES,
    WORKSPACE_PREPARATIONS,
    device_job_written,
    forget_run,
    memory_learned,
    remember_run,
    run_event,
    run_finished,
)
from ...metrics.workflow_metrics import PHASE_ENTERED as _PHASE_ENTERED
from ...metrics.workflow_metrics import REMEMBERED as _REMEMBERED

METRICS: tuple[Metric, ...] = (*row_metrics.METRICS, DEVICE_CHANGE_UNAVAILABLE, DEVICE_CHANGE_RETRIED,
                               DEVICE_MCP_AUTH_CLEARED)


def pause_labels(reason: str, detail: dict[str, Any]) -> tuple[str, str]:
    from ..workflow_runs.pause_causes import cause_of, metric_reason

    return str(detail.get("cause") or cause_of(reason, detail)[0]), metric_reason(reason, detail)


PAUSE_LABELS.provide(pause_labels)


def reset() -> None:
    for metric in METRICS:
        metric.series.clear()
    row_metrics.reset()


__all__ = [
    "DEVICE_BUSY_WAIT", "DEVICE_DISCONNECTS", "DEVICE_TURNS", "DEVICE_TURN_DURATION", "DEVICE_TURN_SECONDS", "JOB_ENDS",
    "METRICS", "MODEL_REFUSED", "PAUSES_BY_CAUSE", "PHASE_DURATION", "PHASE_SECONDS", "PHASE_TURNS",
    "PIPELINE_REPORTS", "REVIEW_FINDINGS", "REVIEW_VERDICTS", "RUN_EVENTS", "RUN_MEMORY_LEARNED", "RUN_MEMORY_USED",
    "RUN_PAUSES", "RUN_STOPS", "SPEC_STUDIO", "TURN_ENDS", "TURN_RUNNING", "WIP_PUSHES", "WORKSPACE_PREPARATIONS",
    "_PHASE_ENTERED", "_REMEMBERED", "device_job_written", "forget_run", "memory_learned", "pause_labels",
    "remember_run", "reset", "run_event", "run_finished",
]
