"""The definition a run started from: its digest on the run, checked before the run is decided or moved."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import signature
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ...models.runtime.flow_definition import FlowDefinitionVersion
from .canvas_layout import LAYOUT_KEY
from .limits import pause_run
from .records import WorkflowRunError
from .states import PAUSE_NEEDS_CONFIGURATION

PIN_KEY = "definition_pin"
DEFINITION_CHANGED, DEFINITION_MISSING = "definition_changed", "definition_missing"
_MESSAGES = {
    DEFINITION_CHANGED: "The workflow version this run started from was altered afterwards; an admin restores it, or "
                        "the run is aborted and started again.",
    DEFINITION_MISSING: "The workflow version this run started from no longer exists; an admin restores it, or the "
                        "run is aborted and started again.",
}


def definition_pin(definition: Any) -> str:
    from .handoff.contract import canonical_hash

    # Where the canvas draws a box is no part of what a run executes.
    return canonical_hash({key: value for key, value in dict(definition or {}).items() if key != LAYOUT_KEY})


def with_pin(context: dict[str, Any] | None, definition: Any) -> dict[str, Any]:
    return {**dict(context or {}), PIN_KEY: definition_pin(definition)}


async def pin_problem(db: AsyncSession, run: WorkflowRun) -> str | None:
    pin, version_id = dict(run.context or {}).get(PIN_KEY), run.flow_definition_version_id
    if not version_id:
        return DEFINITION_MISSING if pin else None
    # The stored column, not the session's cached version row.
    stored = (await db.execute(select(FlowDefinitionVersion.definition_json).where(
        FlowDefinitionVersion.id == version_id))).one_or_none()
    if stored is None:
        return DEFINITION_MISSING
    # A run from before the digest was recorded is bound by its version id alone; adopting today's content as its
    # pin would vouch for something nobody recorded.
    return DEFINITION_CHANGED if pin and definition_pin(stored[0]) != pin else None


async def require_pinned_definition(db: AsyncSession, run: WorkflowRun) -> None:
    if problem := await pin_problem(db, run):
        raise WorkflowRunError(problem, _MESSAGES[problem], 409, state=PAUSE_NEEDS_CONFIGURATION)


async def hold_unpinned(db: AsyncSession, run: WorkflowRun, *, actor_id: str | None,
                        resume: dict[str, Any] | None = None) -> bool:
    problem = await pin_problem(db, run)
    if problem is None:
        return False
    from .handoff.lifecycle import guard_receiver

    await guard_receiver(db, run)
    # Going on enters the node again, so a decision given on the other definition is asked anew.
    await pause_run(db, run, reason=PAUSE_NEEDS_CONFIGURATION, actor_id=actor_id, detail={
        "code": problem, "message": _MESSAGES[problem],
        "resume": resume or {"kind": "restart", "node_id": run.current_node_id}})
    return True


def on_pinned_definition(
    resume_kind: str | None = None, key: str = "",
) -> Callable[[Callable[..., Awaitable[None]]], Callable[..., Awaitable[None]]]:
    def decorate(step: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
        parameters = signature(step)

        @wraps(step)
        async def pinned(db: AsyncSession, run: WorkflowRun, *args: Any, **kwargs: Any) -> None:
            bound = parameters.bind(db, run, *args, **kwargs).arguments
            resume = {"kind": resume_kind, key: bound[key]} if resume_kind else None
            if not await hold_unpinned(db, run, actor_id=bound["actor_id"], resume=resume):
                await step(db, run, *args, **kwargs)
        return pinned
    return decorate


__all__ = ["PIN_KEY", "definition_pin", "hold_unpinned", "on_pinned_definition", "pin_problem",
           "require_pinned_definition", "with_pin"]
