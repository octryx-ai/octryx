"""A flow runs as its author only while the author may still make flows in its Workspace. Otherwise the flow pauses
with the reason on it (``author_left`` / ``author_role_lost``) and the scheduled start is refused, typed."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, Task, User
from ..action_run_contracts.admission import ActionAdmissionError
from ..flow_tasks import is_flow, is_flow_workflow
from .authoring import AUTHOR_ROLES, authors_setting

AUTHOR_LEFT, AUTHOR_ROLE_LOST = "author_left", "author_role_lost"
MESSAGES = {
    AUTHOR_LEFT: "The flow's author is no longer in the Workspace: the flow is paused until someone takes it over.",
    AUTHOR_ROLE_LOST: "The flow's author may no longer make flows in this Workspace: the flow is paused.",
}


class FlowAuthorUnavailableError(ActionAdmissionError):
    def as_metadata(self) -> dict[str, str]:
        return {"code": self.code, "message": MESSAGES[self.code]}


async def author_unavailable(db: AsyncSession, task: Task) -> str | None:
    from ..access_control import get_project_role_for_user

    owner = await db.get(User, task.owner_id) if task.owner_id else None
    project = await db.get(Project, task.project_id) if task.project_id else None
    role = await get_project_role_for_user(db, owner.id, project.id) if owner and owner.is_active and project else None
    if role is None:
        return AUTHOR_LEFT
    return None if role in AUTHOR_ROLES[authors_setting(project)] else AUTHOR_ROLE_LOST


async def refuse_unauthored_flow(db: AsyncSession, task: Task) -> None:
    if not is_flow(task):
        return
    reason = await author_unavailable(db, task)
    if reason is None:
        return
    task.is_active = False
    task.config = {**dict(task.config), "flow": {**dict(task.config["flow"]), "paused_reason": reason}}
    raise FlowAuthorUnavailableError(reason)


__all__ = ["AUTHOR_LEFT", "AUTHOR_ROLE_LOST", "FlowAuthorUnavailableError", "author_unavailable", "is_flow",
           "is_flow_workflow", "refuse_unauthored_flow"]
