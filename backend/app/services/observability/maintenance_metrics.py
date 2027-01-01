"""Maintenance metrics: what the ORM hook counts of checks and runs (:mod:`app.metrics.maintenance_metrics`), and the
reference runs a run of a size class is compared with."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...metrics import maintenance_metrics as row_metrics
from ...metrics.maintenance_metrics import (
    CHECK_FINDINGS,
    COST_USD,
    ESCAPED,
    MAIN_VIOLATIONS,
    PRS_MERGED,
    PRS_REVERTED,
    RUN_COST,
    RUN_DURATION,
    RUN_LABELS,
    RUN_LIST_COST,
    RUN_SECONDS,
    RUN_SESSIONS,
    SESSIONS,
    run_event,
    run_finished,
    usage,
)
from ...metrics.metric_types import Gauge, Metric
from ...metrics.owner_facts import PROMPT_VERSION
from .run_quality_metrics import prompt_version

REFERENCE = Gauge("octryx_run_reference", "Reference runs by workflow, size class, kind (plain, light_measured) and "
                  "measure (cost_usd, duration_seconds, sessions)", ("workflow", "size_class", "kind", "measure"))

METRICS: tuple[Metric, ...] = (*row_metrics.METRICS, REFERENCE)

# A label of the finished runs' series: runs that finished before this module was loaded are counted now.
PROMPT_VERSION.provide(prompt_version)


def load_references(data: dict[str, Any] | None = None) -> None:
    if data is None:
        data = json.loads(Path(__file__).with_name("reference_runs.json").read_text(encoding="utf-8"))
    REFERENCE.series.clear()
    for item in data.get("references") or []:
        for measure in ("cost_usd", "duration_seconds", "sessions"):
            if isinstance(item.get(measure), int | float):
                REFERENCE.set(item[measure], workflow=item.get("workflow"), size_class=item.get("size_class"),
                              kind=item.get("kind"), measure=measure)


def reset() -> None:
    row_metrics.reset()
    load_references()


load_references()

__all__ = ["CHECK_FINDINGS", "COST_USD", "ESCAPED", "MAIN_VIOLATIONS", "METRICS", "PRS_MERGED", "PRS_REVERTED",
           "REFERENCE", "RUN_COST", "RUN_DURATION", "RUN_LABELS", "RUN_LIST_COST", "RUN_SECONDS", "RUN_SESSIONS",
           "SESSIONS", "load_references", "reset", "run_event", "run_finished", "usage"]
