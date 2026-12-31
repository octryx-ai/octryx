"""Whether runs finish without a person, how they prove their result and where they lose time: the counts of
:mod:`app.metrics.run_friction_metrics` and :mod:`app.metrics.run_quality_metrics`, with what only this layer knows."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any

from ...metrics import run_friction_metrics
from ...metrics import run_quality_metrics as row_metrics
from ...metrics.metric_types import Gauge, Metric
from ...metrics.run_friction_metrics import (
    DEVICE_RECONNECTS,
    INTERVENTIONS,
    STOP_NOT_DONE,
    device_reconnected,
    intervention,
    stop_not_done,
)
from ...metrics.run_quality_metrics import (
    DEVICE_WAIT,
    PIPELINE_SKIPPED,
    RED_BEFORE,
    WAIT_SECONDS,
    job_accepted,
    job_queued,
    pipeline_reported,
)

DEVICES_ONLINE = Gauge("octryx_devices_online", "Devices connected to this API process", ())

METRICS: tuple[Metric, ...] = (INTERVENTIONS, RED_BEFORE, PIPELINE_SKIPPED, STOP_NOT_DONE, DEVICE_WAIT,
                               DEVICE_RECONNECTS)


@lru_cache(maxsize=1)
def prompt_version() -> str:
    from ..prompt_catalog.seeds import all_seed_specs

    digest = hashlib.sha256()
    for spec in all_seed_specs():
        digest.update(f"{spec.key}\0{spec.seed}\0".encode())
    return digest.hexdigest()[:8]


def online_lines(hub: Any) -> list[str]:
    connections = getattr(hub, "_connections", {}) or {}
    DEVICES_ONLINE.series.clear()
    DEVICES_ONLINE.set(sum(1 for device_id in list(connections) if hub.connected(device_id)))
    return DEVICES_ONLINE.render()


def reset() -> None:
    DEVICES_ONLINE.series.clear()
    run_friction_metrics.reset()
    row_metrics.reset()


__all__ = ["DEVICE_RECONNECTS", "DEVICE_WAIT", "INTERVENTIONS", "METRICS", "PIPELINE_SKIPPED", "RED_BEFORE",
           "STOP_NOT_DONE", "WAIT_SECONDS", "device_reconnected", "intervention", "job_accepted", "job_queued",
           "online_lines", "pipeline_reported", "prompt_version", "reset", "stop_not_done"]
