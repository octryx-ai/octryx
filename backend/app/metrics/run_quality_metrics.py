"""How runs prove their result and how long a device job waits, counted from the rows that say so."""

from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any

from .metric_types import Counter, Histogram, Metric

WAIT_SECONDS = (1, 5, 15, 30, 60, 120, 300, 600, 1800, 3600)
_REMEMBERED = 4000

RED_BEFORE = Counter("octryx_pipeline_red_before_total", "Pipeline reports by workflow and red-before result"
                     " (proven, unproven, not_required)", ("workflow", "result"))
PIPELINE_SKIPPED = Counter("octryx_pipeline_skipped_total", "Pipeline commands not started because an earlier check"
                           " was red (fail fast), by workflow", ("workflow",))
DEVICE_WAIT = Histogram("octryx_device_wait_seconds", "Seconds from a device job's creation to its device accepting"
                        " the turn, by engine", ("engine",), WAIT_SECONDS)

METRICS: tuple[Metric, ...] = (RED_BEFORE, PIPELINE_SKIPPED, DEVICE_WAIT)

_QUEUED: OrderedDict[str, float] = OrderedDict()  # device job id -> monotonic seconds at its creation


def pipeline_reported(workflow: str, detail: dict[str, Any]) -> None:
    unproven = detail.get("unproven")
    result = "not_required" if unproven is None else "unproven" if unproven else "proven"
    RED_BEFORE.inc(workflow=workflow, result=result)
    commands = detail.get("commands") if isinstance(detail.get("commands"), list) else []
    skipped = sum(1 for item in commands if isinstance(item, dict) and item.get("skipped"))
    if skipped:
        PIPELINE_SKIPPED.inc(skipped, workflow=workflow)


def job_queued(job_id: str) -> None:
    _QUEUED[job_id] = time.monotonic()
    while len(_QUEUED) > _REMEMBERED:
        _QUEUED.popitem(last=False)


def job_accepted(job_id: str, engine: str) -> None:
    queued = _QUEUED.pop(job_id, None)
    if queued is not None:
        DEVICE_WAIT.observe(max(0.0, time.monotonic() - queued), engine=engine)


def reset() -> None:
    for metric in METRICS:
        metric.series.clear()
    _QUEUED.clear()


__all__ = ["DEVICE_WAIT", "METRICS", "PIPELINE_SKIPPED", "RED_BEFORE", "WAIT_SECONDS", "job_accepted", "job_queued",
           "pipeline_reported", "reset"]
