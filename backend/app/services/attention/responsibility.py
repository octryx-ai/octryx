"""Personal relevance only. Callers independently enforce workspace and evidence access."""

from sqlalchemy import func, or_, select
from sqlalchemy.sql.elements import ColumnElement

from ...models import User, WorkItem
from ...models.runtime.work_item_claim import WorkItemClaim
from ...time_utils import utc_now
from ..linked_accounts.assignment import assignment_filter


async def assigned_to(db, user: User, *, preference_workspace: str | None = None) -> ColumnElement[bool]:
    names = {str(value or "").strip().lower() for value in (user.username, user.email)} - {""}
    assignee = func.lower(func.trim(WorkItem.assignee))
    return await assignment_filter(db, user.id, assignee.in_(names), preference_workspace=preference_workspace)


def active_claim(user_id: str) -> ColumnElement[bool]:
    return select(WorkItemClaim.id).where(
        WorkItemClaim.project_id == WorkItem.project_id,
        WorkItemClaim.work_item_id == WorkItem.id,
        WorkItemClaim.holder_user_id == user_id,
        WorkItemClaim.released_at.is_(None),
        WorkItemClaim.lease_until > utc_now(),
    ).exists()


async def responsible_for(db, user: User) -> ColumnElement[bool]:
    return or_(await assigned_to(db, user), active_claim(user.id))
