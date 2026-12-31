"""The event a run records when its open pull request has a new head; the review bot reads it and reviews at once."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...review_bot_contracts import REVIEW_WORKFLOW_KEY
from ..records import record_event

EVENT_KIND = "pr_head_ready"


def head_ready(db: AsyncSession, run: WorkflowRun) -> None:
    pr = dict(run.pull_request or {})
    if run.workflow_key == REVIEW_WORKFLOW_KEY or not pr.get("id") or pr.get("state", "open") != "open":
        return
    record_event(db, run, EVENT_KIND, node_id=run.current_node_id, detail={
        "pr_id": str(pr["id"]), "head_sha": str(dict(run.context or {}).get("head_sha") or "")})


__all__ = ["EVENT_KIND", "head_ready"]
