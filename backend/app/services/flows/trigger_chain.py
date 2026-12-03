"""The causal chain of a triggered start (the runs and flows that led to it, through handoff parents too): a flow never
starts again inside its own chain, and no chain grows past a few flows. Loop protection, not a usage cap."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import TriggerEvent, WorkflowRun

CODE = "trigger_chain_too_deep"
PREFIX = "loop protection: "  # the refusal in words on the flow's row; its audit names CODE
MAX_DEPTH = 5
CONTEXT_KEY = "trigger_chain"
AMBIENT_KEY = "caused_within_run"  # a run event's other cause: the run whose step it happened in
_MAX_PARENTS = 20


def _before(run: WorkflowRun) -> str | None:
    # The run this one continues: its handoff parent, the triage that routed it, or the story before it in an epic.
    from ..workflow_runs.epic_chain import CHAIN_KEY
    from ..workflow_runs.triage_routing import ROUTED_FROM_KEY

    context = dict(run.context or {})
    return run.parent_run_id or dict(context.get(ROUTED_FROM_KEY) or {}).get("run_id") or dict(
        context.get(CHAIN_KEY) or {}).get("after_run")


async def _lineage(db: AsyncSession, run_id: str) -> list[WorkflowRun]:
    path: list[WorkflowRun] = []
    run = await db.get(WorkflowRun, run_id)
    while run is not None and run not in path and len(path) < _MAX_PARENTS:
        path.append(run)
        before = _before(run)
        run = await db.get(WorkflowRun, before) if before else None
    return path[::-1]


async def _chain_of(db: AsyncSession, run_id: str) -> list[dict[str, str]]:
    chain: list[dict[str, str]] = []
    for run in await _lineage(db, run_id):
        inherited = dict(run.context or {}).get(CONTEXT_KEY) or []
        chain.extend(link for link in inherited if isinstance(link, dict) and link.get("run"))
        chain.append({"flow": run.workflow_key, "run": run.id})
    return chain


async def _causes(db: AsyncSession, event: TriggerEvent) -> list[str]:
    from ...models import WorkflowRunSession

    runs = [cause for cause in (event.caused_by_run, dict(event.data or {}).get(AMBIENT_KEY)) if cause]
    if event.caused_by_session:  # a device phase's write names its session when its run was not known yet
        runs += list((await db.execute(select(WorkflowRunSession.run_id).where(
            WorkflowRunSession.session_id == event.caused_by_session))).scalars())
    return runs


async def event_chain(db: AsyncSession, events: list[TriggerEvent]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for event in events:
        for run_id in await _causes(db, event):
            for link in await _chain_of(db, run_id):
                merged.setdefault(link["run"], {"flow": str(link.get("flow") or ""), "run": link["run"]})
    return list(merged.values())


def refused(flow_key: str, chain: list[dict[str, str]]) -> str | None:
    flows = {link["flow"] for link in chain}
    if flow_key in flows:
        return f"{PREFIX}this flow already ran in the chain of changes that led here"
    if len(flows) >= MAX_DEPTH:
        return f"{PREFIX}{len(flows)} flows in a row already led here, at most {MAX_DEPTH}"
    return None


__all__ = ["AMBIENT_KEY", "CODE", "CONTEXT_KEY", "PREFIX", "MAX_DEPTH", "event_chain", "refused"]
