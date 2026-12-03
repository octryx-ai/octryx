"""A flow run's brief page: the composed brief with the items it cites, from what that run gathered only, and where
it was posted. A run of another flow, or of another Workspace, answers the same 404 as an unknown flow."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, WorkflowRun
from ..workflow_runs.sources.compose import composed_view
from ..workflow_runs.sources.contract import ITEM_TEXT_FIELDS, ITEM_TIME_FIELDS
from ..workflow_runs.sources.gather import gathered_view
from ..workflow_runs.sources.post import posted_view
from ..workflow_runs.sources.team_trends_block import trends_view
from ..workflow_runs.sources.team_view import team_view
from .provenance import approval_of, run_provenance
from .views import NOT_FOUND, flow_key, visible_flow


def _cited_items(run: WorkflowRun, cited: list[str]) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for step, entry in gathered_view(run).items():
        for item in entry.get("items") or []:
            # The page shows the normalized fields; an item's raw record stays with the run.
            shown = {name: item.get(name) for name in ITEM_TEXT_FIELDS + ITEM_TIME_FIELDS}
            found.setdefault(str(item.get("id")), {**shown, "step": step, "from": entry.get("title") or step})
    return [found[item_id] for item_id in dict.fromkeys(cited) if item_id in found]


async def _flow_run(db: AsyncSession, user: User, flow_id: str, run_id: str) -> tuple[Any, WorkflowRun]:
    task, _role = await visible_flow(db, user, flow_id)
    run = await db.get(WorkflowRun, str(run_id or ""))
    if run is None or run.workflow_key != flow_key(task) or run.project_id != task.project_id:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return task, run


async def read_provenance(db: AsyncSession, *, user: User, flow_id: str, run_id: str) -> dict[str, Any]:
    _task, run = await _flow_run(db, user, flow_id, run_id)
    return await run_provenance(db, run)


async def read_brief(db: AsyncSession, *, user: User, flow_id: str, run_id: str) -> dict[str, Any]:
    task, run = await _flow_run(db, user, flow_id, run_id)
    composed = composed_view(run)
    brief = None if composed is None else {
        "text": composed.get("brief"), "model": composed.get("model"), "truncated": bool(composed.get("truncated")),
        "shown": composed.get("shown"), "gathered": composed.get("gathered")}
    return {
        "flow": {"id": task.id, "name": task.name, "workspace_id": task.project_id},
        "run": {"id": run.id, "status": run.status, "outcome": run.outcome, "node": run.current_node_id,
                "created_at": run.created_at.isoformat() if run.created_at else None},
        "brief": brief,
        "items": _cited_items(run, [str(item) for item in (composed or {}).get("cited") or []]),
        "posted": posted_view(run),
        "team": team_view(run),
        "trends": trends_view(run),
        "approval": await approval_of(db, run),
    }


__all__ = ["read_brief", "read_provenance"]
