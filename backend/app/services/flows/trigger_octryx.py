"""Octryx's own event types as a flow's When offers them, and their collectors wherever flows are dispatched. The run,
pull request and check facts belong to the runs (workflow_runs/run_events.py); epic and pool events live beside this."""

from __future__ import annotations

from ..workflow_runs.run_events import (
    CHECK_RED,
    PR_OPENED,
    RUN_FAILED,
    RUN_PAUSED,
    SOURCE,
    cause,
    changed,
    check_red,
    classification,
    collect_pull_request,
    collect_run,
    item_external,
    register_run_events,
    within,
    workspace_level,
    workspace_of,
)
from .trigger_catalog import EventType, register_event_type

POOL_STALLED, EPIC_DONE = "octryx.pool.stalled", "octryx.epic.done"
TYPES = (
    EventType(RUN_FAILED, "A run fails", "run", ("kind", "text")),
    EventType(RUN_PAUSED, "A run pauses and waits for someone", "run", ("kind", "status", "text")),
    EventType(PR_OPENED, "A pull request is opened", "pull_request", ("assignee", "text")),
    EventType(CHECK_RED, "A check turns red (build, pipeline or gate)", "check", ("kind", "text")),
    EventType(POOL_STALLED, "A session in the pool waits an hour with nobody taking it", "handover", ("text",)),
    EventType(EPIC_DONE, "Every story of an Epic is done", "work_item", ("text",)),
)


def register_octryx_events() -> None:
    from .trigger_octryx_epics import register_epic_events

    for event_type in TYPES:
        register_event_type(event_type)
    register_run_events()  # before the epics: a flush writes its red checks first
    register_epic_events()


register_octryx_events()

__all__ = ["CHECK_RED", "EPIC_DONE", "POOL_STALLED", "PR_OPENED", "RUN_FAILED", "RUN_PAUSED", "SOURCE", "TYPES",
           "cause", "changed", "check_red", "classification", "collect_pull_request", "collect_run", "item_external",
           "register_octryx_events", "within", "workspace_level", "workspace_of"]
