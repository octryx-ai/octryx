"""A plugin image may maintain a role catalog only while upgrading that Workspace's activation."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ..access_control import workspace_visible

SERVICE_USERNAME = "octryx-image-plugins"
ACCOUNT_TYPE = "plugin_service"
#: What an upgrade changes on a role. Never the trusted flag: a person opts in to writes without confirmation.
IMAGE_SETTINGS = frozenset({"roles"})
_SCOPE = "plugin_image_role_update"


@contextmanager
def image_role_update(db: AsyncSession, user: User, workspace_id: str) -> Iterator[None]:
    if (not workspace_id or _SCOPE in db.info or user.username != SERVICE_USERNAME or user.is_active
            or user.account_type != ACCOUNT_TYPE or user.auth_source != ACCOUNT_TYPE):
        raise RuntimeError("Image role maintenance requires the dedicated image principal and one Workspace")
    db.info[_SCOPE] = (user.id, workspace_id)
    try:
        yield
    finally:
        db.info.pop(_SCOPE, None)


async def visible_catalog(db: AsyncSession, user: User, workspace_id: str) -> bool:
    if db.info.get(_SCOPE) != (user.id, workspace_id):
        return await workspace_visible(db, user.id, workspace_id)
    # The normal admin check still runs on every edit. This exception grants no general Workspace access.
    return await _shared_workspace(db, workspace_id)


async def _shared_workspace(db: AsyncSession, workspace_id: str) -> bool:
    return await db.scalar(select(Project.id).where(
        Project.id == workspace_id, Project.access_mode != "private"
    )) is not None


async def image_may_change(db: AsyncSession, user: User, workspace_id: str | None, setting: str) -> bool:
    # Stands in for the active account only: the image principal never signs in, so it is inactive by design. The
    # caller still checks its admin right. Read from the database, since an edit may have waited for a lock.
    if setting not in IMAGE_SETTINGS or not workspace_id or db.info.get(_SCOPE) != (user.id, workspace_id):
        return False
    principal = (await db.execute(select(
        User.username, User.account_type, User.auth_source, User.is_active).where(User.id == user.id))).first()
    if principal is None or tuple(principal) != (SERVICE_USERNAME, ACCOUNT_TYPE, ACCOUNT_TYPE, False):
        return False
    return await _shared_workspace(db, workspace_id)
