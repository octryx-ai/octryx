"""What workflow runs can do with this provider: tickets, the issue status watch and an Action's project key."""

from __future__ import annotations

from typing import Any

CAPABILITIES = frozenset({"tickets"})
CONDITIONS = {"jira.status": "work_state"}
PROJECT_KEY = "jira_project_key"
CONTEXT_KEYS = (PROJECT_KEY,)


def run_context(config: dict[str, Any]) -> dict[str, Any]:
    return {PROJECT_KEY: str(config.get(PROJECT_KEY) or "").strip()[:40] or None}


def matches(event: Any, target: dict[str, Any]) -> bool:
    from app.services.workflow_runs.watch_matching import same_value

    return (same_value(event.ticket_key, target.get("ticket_key"))
            and same_value(event.work_state, target.get("work_state")))


async def observed(db: Any, run: Any, condition: str, params: dict[str, Any]) -> bool:
    from app.models.runtime.secure_work import WorkItem
    from app.services.workflow_runs.watch_matching import same_value

    wanted = params.get(CONDITIONS[condition])
    item = await db.get(WorkItem, run.work_item_id) if wanted and run.work_item_id else None
    return item is not None and same_value(item.work_state, wanted)
