"""The ticket writes of workflow runs outside the typed actions: rounds, follow-ups, bug reports and story splits."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.connector_packs.jira.actions import JIRA_COMMENT, JIRA_CREATE_ISSUE
from app.models import WorkflowRun
from app.models.runtime.secure_work import WorkItem
from app.services.workflow_runs.platform import dispatch, jira
from app.services.workflow_runs.platform.dispatch import ToolOutcome
from app.services.workflow_runs.platform.external_writes import ISSUE_PREFIX, UNCERTAIN_CODE, reconcile, send_once
from app.services.workflow_runs.platform.jira_writes import comment_slot, issue_lookup, with_reference
from app.services.workflow_runs.platform.story_writes import STORY_SLOT, story_slot

LABEL = "Jira"
COMMENT_ACTION, CREATE_ACTION = JIRA_COMMENT, JIRA_CREATE_ISSUE


WRITE_PREFIX = "jira."
ISSUE_KEY = re.compile(r"[A-Z][A-Z0-9_]*-[1-9][0-9]*")


def is_issue(slot: str) -> bool:
    from app.services.workflow_runs.platform.external_writes import FOLLOW_UP_SLOT, TICKET_SLOT

    return slot in (TICKET_SLOT, FOLLOW_UP_SLOT) or slot.startswith(("jira.issue:documentation_follow_up:", STORY_SLOT))


def confirmation_subject(run: WorkflowRun, slot: str) -> tuple[str, str] | None:
    from app.services.workflow_runs.platform.external_writes import COMMENT_PREFIX, ROUND_PREFIX, link_slot

    if is_issue(slot):
        return LABEL, "issue"
    link = link_slot(str((run.context or {}).get("follow_up_issue") or ""))
    return (LABEL, "comment") if slot == link or slot.startswith((COMMENT_PREFIX, ROUND_PREFIX)) else None


async def comment_round(db: AsyncSession, run: WorkflowRun, edge_id: str) -> ToolOutcome:
    return await jira.comment(db, run, {"text_from": "findings"}, round_edge=edge_id)


async def create_follow_up(db: AsyncSession, run: WorkflowRun, issue_type: str) -> ToolOutcome:
    return await jira.create_issue(db, run, {
        "issue_type": issue_type, "follow_up": True, "summary_from": "work_item", "description_from": "findings"})


async def has_ticket(db: AsyncSession, run: WorkflowRun) -> bool:
    return bool(run.ticket_key) and await jira.platform_item(db, run) is None


async def comment_report(db: AsyncSession, run: WorkflowRun, event: str, body: str) -> str | ToolOutcome:
    # What to note about the comment, or the outcome of one that may have been sent.
    if not await has_ticket(db, run):
        return "no Jira ticket"
    from app.services.ai_marking import run_marking_facts, with_marker

    facts = await run_marking_facts(db, run)
    outcome = await jira.send_comment(db, run, comment_slot(run, f"bug_{event}"), body,
                                       lambda ref: with_marker(with_reference(body, ref), facts))
    if outcome.ok:
        return "commented"
    return outcome if outcome.result.get("code") == UNCERTAIN_CODE else f"comment failed: {outcome.reason}"


async def project_key(db: AsyncSession, run: WorkflowRun) -> str:
    return await jira.resolve_project_key(db, run, {})


async def find_issue(db: AsyncSession, run: WorkflowRun, intent: dict[str, Any]) -> ToolOutcome:
    # Settle an issue write whose reply was lost: its ``ticket_id``, or the outcome that keeps it open.
    return await reconcile(db, run, intent, issue_lookup(jira.issue_search(db, run)))


async def create_story(db: AsyncSession, run: WorkflowRun, epic: WorkItem, *, title: str, description: str,
                       issue_type: str, dispatch_tool: Callable[..., Any]) -> ToolOutcome:
    async def send(ref: str) -> ToolOutcome:
        return await dispatch_tool(db, run, "create_jira_ticket", {
            "project_key": str(epic.source_project_key or "").strip() or epic.source_key.split("-")[0],
            "summary": title, "description": description, "issue_type": issue_type,
            "parent_key": epic.source_key, "labels": ["workflow-run", ref],
        }, capability_class="deliver")

    return await send_once(db, run, slot=story_slot(epic.source_key, title), send=send,
                           lookup=issue_lookup(jira.issue_search(db, run)), receipt_key="ticket_id")


def _documentation_slot(followup: dict[str, Any]) -> str:
    # One issue per declared follow-up: a changed summary keeps the slot, another rejection is another follow-up.
    declared = f"{followup.get('purpose')}\n{followup.get('decision_id') or followup.get('reason')}"
    return f"{ISSUE_PREFIX}documentation_follow_up:{hashlib.sha256(declared.encode()).hexdigest()[:16]}"


async def create_documentation_follow_up(db: AsyncSession, run: WorkflowRun, followup: dict[str, Any],
                                         authorised: dict[str, Any]) -> ToolOutcome:
    async def send(ref: str) -> ToolOutcome:
        return await dispatch.dispatch_tool(db, run, "create_jira_ticket", {
            "project_key": authorised["project_key"], "summary": authorised["summary"],
            "description": authorised["description"], "issue_type": authorised["issue_type"],
            "labels": ["workflow-run", "follow-up", ref]}, capability_class="deliver")

    return await send_once(db, run, slot=_documentation_slot(followup), send=send,
                           lookup=issue_lookup(jira.issue_search(db, run)), receipt_key="ticket_id")


async def read_ticket(db: AsyncSession, run: WorkflowRun, key: str) -> ToolOutcome:
    return await dispatch.dispatch_tool(db, run, "get_jira_ticket", {"ticket_id": key}, capability_class="read_only")


__all__ = ["WRITE_PREFIX", "ISSUE_KEY", "confirmation_subject", "is_issue",
           "COMMENT_ACTION", "CREATE_ACTION", "LABEL", "comment_report", "comment_round",
           "create_documentation_follow_up", "create_follow_up", "create_story", "find_issue", "has_ticket",
           "project_key", "read_ticket"]
