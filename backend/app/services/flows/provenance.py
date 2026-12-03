"""A flow run's provenance in the PROV shape (entity, activities, used, agents, approval): a projection of what the run
already records, kept with the run; nothing is logged twice."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, WorkflowRun, WorkflowRunDecision
from ..workflow_runs.sources.compose import COMPOSED_KEY
from ..workflow_runs.sources.gather import gathered_view
from ..workflow_runs.sources.post import POSTED_KEY
from ..workflow_runs.sources.team_trends_block import TRENDS_KEY
from ..workflow_runs.sources.team_view import TEAM_VIEW_KEY

LET_ON = ("confirmed", "approved")


async def approval_of(db: AsyncSession, run: WorkflowRun) -> dict[str, Any] | None:
    from ..workflow_runs.graph import NODE_APPROVAL, NODE_CONFIRMATION, graph_for_run
    from ..workflow_runs.sources.data_flow import COMPOSED_BRIEF

    graph = await graph_for_run(db, run)
    showing = [node.id for node in graph.nodes.values()
               if node.kind in (NODE_CONFIRMATION, NODE_APPROVAL) and node.config.get("shows") == COMPOSED_BRIEF]
    if not showing:
        return None
    decision = (await db.execute(
        select(WorkflowRunDecision)
        .where(WorkflowRunDecision.run_id == run.id, WorkflowRunDecision.action.in_(LET_ON),
               WorkflowRunDecision.node_id.in_(showing))
        .order_by(WorkflowRunDecision.created_at.desc()).limit(1))).scalar_one_or_none()
    if decision is None:
        return None
    person = await db.get(User, decision.decided_by) if decision.decided_by else None
    name = (person.display_name or person.username) if person is not None else None
    return {"by": decision.decided_by, "name": name,
            "at": decision.created_at.isoformat() if decision.created_at else None, "step": decision.node_id}


def _activities(run: WorkflowRun) -> list[dict[str, Any]]:
    context = dict(run.context or {})
    activities = [{"step": step, "kind": "gather", "source": entry.get("source"), "title": entry.get("title"),
                   "external": bool(entry.get("external")),
                   "items": [str(item.get("id")) for item in entry.get("items") or []]}
                  for step, entry in gathered_view(run).items()]
    activities += [{"step": step, "kind": "who_does_what", "items": view.get("items")}
                   for step, view in dict(context.get(TEAM_VIEW_KEY) or {}).items()]
    activities += [{"step": step, "kind": "team_trends", "days": view.get("days"),
                    "customers": len(view.get("customers") or [])}
                   for step, view in dict(context.get(TRENDS_KEY) or {}).items()]
    activities += [{"step": step, "kind": "compose", "model": entry.get("model"),
                    "cited": list(entry.get("cited") or []), "tokens_in": entry.get("tokens_in"),
                    "tokens_out": entry.get("tokens_out"), "from_trends": bool(entry.get("from_trends"))}
                   for step, entry in dict(context.get(COMPOSED_KEY) or {}).items()]
    activities += [{"step": step, "kind": "post", "target": entry.get("target"), "target_id": entry.get("target_id"),
                    "at": entry.get("at")}
                   for step, entry in dict(context.get(POSTED_KEY) or {}).items()]
    return activities


async def run_provenance(db: AsyncSession, run: WorkflowRun) -> dict[str, Any]:
    activities = _activities(run)
    composed = [activity for activity in activities if activity["kind"] == "compose"]
    approval = await approval_of(db, run)
    return {
        "entity": {"kind": "brief", "run_id": run.id, "workflow": run.workflow_key, "workspace_id": run.project_id,
                   "created_at": run.created_at.isoformat() if run.created_at else None},
        "activities": activities,
        "used": list(dict.fromkeys(item for activity in composed for item in activity["cited"])),
        "agents": {"requester": run.requested_by,
                   "models": sorted({str(activity["model"]) for activity in composed if activity.get("model")}),
                   "sources": sorted({str(activity["source"]) for activity in activities
                                      if activity["kind"] == "gather" and activity.get("source")}),
                   "approver": approval["by"] if approval else None},
        "approval": approval,
    }


__all__ = ["approval_of", "run_provenance"]
