"""Where a run needed a person, was not done yet or lost its device, counted by the service that sees it happen."""

from __future__ import annotations

from typing import Any

from .hook import on_commit
from .maintenance_metrics import loaded_context
from .metric_types import Counter, Metric

INTERVENTIONS = Counter("octryx_run_interventions_total", "A person acted on a run (continue, change the plan, abort,"
                        " take over, retry, handover, emergency stop ...) by workflow, start size class, workflow"
                        " version and action", ("workflow", "size_class", "workflow_version", "action"))
STOP_NOT_DONE = Counter("octryx_stop_not_done_total", "Run phase Stops refused as not done, by workflow and failed"
                        " check type", ("workflow", "check"))
DEVICE_RECONNECTS = Counter("octryx_device_reconnects_total", "Device connections that replaced a still attached one"
                            " (a reconnect)", ())

METRICS: tuple[Metric, ...] = (INTERVENTIONS, STOP_NOT_DONE, DEVICE_RECONNECTS)


def _size_class(run: Any) -> str:
    entry = dict(loaded_context(run).get("size_class") or {})
    return str(entry.get("initial") or entry.get("class") or "none")


def intervention(db: Any, run: Any, action: str) -> None:
    labels = {"workflow": str(getattr(run, "workflow_key", "") or "unknown"), "size_class": _size_class(run),
              "workflow_version": str(getattr(run, "workflow_version", "") or "none"), "action": action or "unknown"}
    on_commit(db, lambda: INTERVENTIONS.inc(**labels))


def stop_not_done(workflow: str, failed: list[Any]) -> None:
    for result in failed:
        STOP_NOT_DONE.inc(workflow=workflow or "unknown", check=str(getattr(result, "type", "") or "unknown"))


def device_reconnected() -> None:
    DEVICE_RECONNECTS.inc()


def reset() -> None:
    for metric in METRICS:
        metric.series.clear()


__all__ = ["DEVICE_RECONNECTS", "INTERVENTIONS", "METRICS", "STOP_NOT_DONE", "device_reconnected", "intervention",
           "reset", "stop_not_done"]
