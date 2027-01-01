"""May a run still act as its requester? Asked when a decision resumes it and before each of its tool calls."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User, WorkflowRun
from ...models.security.service_identity import ACCOUNT_TYPE_WEBHOOK_SERVICE, has_viewer_binding
from ..secure_work.access import work_scope_project_ids
from ..workspace_access.private_workspace import refuse_foreign_private
from .access import run_access
from .limits import pause_run
from .records import reclaim_run
from .states import PAUSE_NEEDS_CONFIGURATION, STATUS_RUNNING

ACCESS_REVOKED = "requester_access_revoked"
ACCESS_REVOKED_MESSAGE = ("The run acts as its requester, who no longer has access to this Workspace. Restore the "
                          "access or hand the run over, then continue it.")


async def _identity(db: AsyncSession, user_id: str | None, project_id: str | None) -> User | None:
    # Columns, not loaded rows: a cached Workspace or person may be from before the right was revoked.
    if project_id and (await db.scalar(select(Project.is_active).where(Project.id == project_id))) is not True:
        return None
    user = await db.get(User, user_id) if user_id else None
    if user is not None and user.account_type == ACCOUNT_TYPE_WEBHOOK_SERVICE:
        # A webhook's own account is the viewer of its one Workspace and nothing else, as for its agent turns.
        return user if project_id and await has_viewer_binding(db, user.id, project_id) else None
    return user


async def requester_may_act(db: AsyncSession, run: WorkflowRun) -> bool:
    user = await _identity(db, run.requested_by, run.project_id)
    return user is not None and await run_access(db, run, user) == "write"  # "none" for an inactive identity


async def person_may_act(db: AsyncSession, user_id: str, project_id: str) -> bool:
    user = await _identity(db, user_id, project_id)
    if user is None or await refuse_foreign_private(db, project_id, user.id):
        return False
    scope = await work_scope_project_ids(db, user)
    return scope is None or project_id in scope


async def _pause(db: AsyncSession, run: WorkflowRun, *, actor_id: str | None) -> None:
    # Going on enters the node again, so a decision given for the revoked identity is asked anew.
    await pause_run(db, run, reason=PAUSE_NEEDS_CONFIGURATION, actor_id=actor_id, detail={
        "code": ACCESS_REVOKED, "message": ACCESS_REVOKED_MESSAGE,
        "resume": {"kind": "restart", "node_id": run.current_node_id}})


async def hold_revoked(db: AsyncSession, run: WorkflowRun, *, actor_id: str | None) -> bool:
    if await requester_may_act(db, run):
        return False
    await _pause(db, run, actor_id=actor_id)
    return True


async def refuse_revoked_call(db: AsyncSession, run: WorkflowRun) -> bool:
    if await requester_may_act(db, run):
        return False
    # Only a moving run is paused: a waiting, paused or finished one keeps its state, the call is refused anyway.
    if run.status == STATUS_RUNNING and await reclaim_run(db, run):
        await _pause(db, run, actor_id=None)
    return True


__all__ = ["ACCESS_REVOKED", "ACCESS_REVOKED_MESSAGE", "hold_revoked", "person_may_act", "refuse_revoked_call",
           "requester_may_act"]
