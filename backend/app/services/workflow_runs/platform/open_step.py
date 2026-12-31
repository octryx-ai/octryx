"""The platform step a run is in: the receipts of its writes stay stored until it succeeds (``external_writes``)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from ....models import WorkflowRun

# run id -> node id. Emptied at the end of the step: a background task it started keeps a copy of the context.
_STEP: ContextVar[dict[str, str] | None] = ContextVar("octryx_workflow_open_step", default=None)


@contextmanager
def open_step(run: WorkflowRun, node_id: str) -> Iterator[None]:
    step = {run.id: node_id}
    token = _STEP.set(step)
    try:
        yield
    finally:
        step.clear()
        _STEP.reset(token)


def current_step(run: WorkflowRun) -> str | None:
    return (_STEP.get() or {}).get(run.id)


__all__ = ["current_step", "open_step"]
