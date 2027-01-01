"""Resolve a review ticket within the configured project boundary."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WorkflowRun, WorkItem

logger = logging.getLogger(__name__)


async def projects(db: AsyncSession, project_id: str) -> set[str]:
    from sqlalchemy import select

    from app.models.project.knowledge_source_sync import KnowledgeSourceConnector
    from app.services.workflow_routing.phased_start_jira import workspace_jira_projects

    from . import PROVIDER
    from .records import scope_projects

    keys = await workspace_jira_projects(db, project_id)
    scopes = await db.scalars(select(KnowledgeSourceConnector.scope).where(
        KnowledgeSourceConnector.project_id == project_id, KnowledgeSourceConnector.kind == PROVIDER.key
    ))
    return keys | scope_projects(scopes)


async def fetch(db: AsyncSession, run: WorkflowRun, key: str) -> WorkItem | None:
    from app.models import User
    from app.services.workflow_routing.phased_start_jira import jira_work_item
    from app.services.workflow_runs.platform.dispatch import dispatch_tool

    read = await dispatch_tool(db, run, "get_jira_ticket", {"ticket_id": key}, capability_class="read_only")
    if not read.ok:
        logger.info("pr_review_bot.ticket_unreadable key=%s reason=%s", key, read.reason)
        return None
    issue = dict(read.result or {})
    user = await db.get(User, run.requested_by) if run.requested_by else None
    if user is None:
        return None
    return await jira_work_item(db, user=user, project_id=str(run.project_id), item={
        "title": str(issue.get("summary") or key), "description": str(issue.get("description") or "")},
        jira={"key": key, "id": issue.get("id"), "project_key": key.rsplit("-", 1)[0],
              "issue_type": str(issue.get("issue_type") or "Task")})
