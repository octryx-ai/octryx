"""What one person may do with a workflow run in their queue: whether they decide it, where it opens and its step."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...models.runtime.workflow_run import WorkflowRun
from ..session_contracts.access import require_session_access
from ..workflow_run_contracts.session_runs import main_session_id
from ..workflow_runs.graph import graph_for_run
from ..workflow_runs.hitl_actions import decision_actions
from ..workflow_runs.product_owner_wait import REASON_SPEC_APPROVAL, studio_address
from ..workflow_runs.responsible import is_responsible
from ..workflow_runs.states import STATUS_WAITING, WAITING_REPLY, WAITING_WATCH

logger = logging.getLogger(__name__)


async def opens_session(db: AsyncSession, session_id: str | None, user: User) -> bool:
    if not session_id:
        return False
    try:
        await require_session_access(db, session_id=session_id, user_id=user.id)
    except HTTPException:
        return False
    return True


async def current_node(db: AsyncSession, run: WorkflowRun) -> Any | None:
    try:
        return (await graph_for_run(db, run)).nodes.get(str(run.current_node_id or ""))
    except Exception:  # noqa: BLE001 - a run whose flow cannot be read still lists, without a decision
        logger.warning("The flow of workflow run %s cannot be read", run.id, exc_info=True)
        return None


async def decides_run(db: AsyncSession, run: WorkflowRun, node: Any | None, user: User, access: str) -> bool:
    # The offer rule of ``require_run_action``: a reader decides only as authored decider or responsible person.
    if run.status != STATUS_WAITING:
        return False
    own, authored = run.requested_by == user.id, node is not None and "decider" in node.config
    if run.waiting_kind == WAITING_REPLY and not authored:
        return own  # a plain question is answered in the requester's thread
    if run.waiting_kind == WAITING_WATCH:  # nobody else was asked to review the requester's pull request
        return own and bool(dict(run.pull_request or {}).get("reviewer_skipped"))
    if node is None or not (access == "write" or authored or is_responsible(run, user)):
        return False
    return bool(await decision_actions(db, run, user=user))


async def run_href(db: AsyncSession, run: WorkflowRun, user: User, *, decides: bool) -> str:
    waiting = dict(dict(run.node_state or {}).get("waiting") or {})
    if decides and waiting.get("reason") == REASON_SPEC_APPROVAL:
        return f"{studio_address(run.id)}&workspace_id={run.project_id}"
    session_id = await main_session_id(db, run)
    if await opens_session(db, session_id, user):
        return f"/chat?session_id={session_id}"
    # A decider without access to the thread gets the Runs list with the run marked, never the thread.
    return f"/chat?area=work&work_view=runs&workspace_id={run.project_id}&runs_at={run.id}"


def run_step(run: WorkflowRun, node: Any | None, *, decides: bool) -> str | None:
    title = str(getattr(node, "title", "") or run.current_node_id or "")
    if run.status == STATUS_WAITING and not decides and run.waiting_kind:  # it waits, but not for this person
        return " · ".join(part for part in (title, run.waiting_kind.replace("_", " ")) if part)
    return title or None


__all__ = ["current_node", "decides_run", "opens_session", "run_href", "run_step"]
