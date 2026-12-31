"""Creates a person's private Workspace and keeps its inherited policy current. Who may see one: ``workspace_access``,
whose rules stay importable from here."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, Project, User, UserProject
from ...time_utils import utc_now
from ..workspace_access.private_workspace import (
    OWNER_ROLE,
    PRIVATE_ACCESS_MODE,
    PrivateWorkspace,
    foreign_private,
    foreign_private_filter,
    hidden_private_ids,
    is_private,
    outside_foreign_private,
    owned_private_workspace,
    owns_private_workspace,
    private_project,
    private_role,
    refuse_foreign_private,
    refuse_foreign_private_session,
    without_foreign_private,
)

PRIVATE_SOURCE_TYPE = "private"
DISPLAY_NAME = "Private"
REASON_PRIVATE_WORKSPACE = "private_workspace"


def _name(user: User) -> str:
    handle = str(getattr(user, "username", "") or getattr(user, "email", "") or user.id)[:120]
    return f"{DISPLAY_NAME} · {handle}"


# The policy a private Workspace takes from the Instance's default Workspace: the same model grant,
# data classification, seat rule, cost limits and trace capture as everybody's default. Admins
# maintain these once, on the default Workspace, for every private Workspace; they never open a private one.
# ``knowledge_episode_policy`` is the owner's choice and never inherited (private chats must
# not be summarised into knowledge because an admin switched it on in the default Workspace).
TEMPLATE_KEYS = ("model_policy", "data_policy", "trace_capture", "agent_gateway_policy", "runtime_cost_limits")
TEMPLATE_DIGEST_KEY = "private_template_digest"


async def template_policy(db: AsyncSession) -> dict:
    from .default_workspace import default_workspace_id  # noqa: PLC0415

    default_id = await default_workspace_id(db)
    template = await db.get(Project, default_id) if default_id else None
    if template is None or is_private(template) or not isinstance(template.config, dict):
        return {}
    return {key: template.config[key] for key in TEMPLATE_KEYS if key in template.config}


async def sync_template_policy(db: AsyncSession, project: Project) -> bool:
    if not is_private(project):
        return False
    import hashlib  # noqa: PLC0415
    import json  # noqa: PLC0415

    policy = await template_policy(db)
    digest = hashlib.sha256(json.dumps(policy, sort_keys=True, default=str).encode()).hexdigest()[:32]
    config = dict(project.config or {})
    if config.get(TEMPLATE_DIGEST_KEY) == digest:
        return False
    project.config = {**config, **policy, TEMPLATE_DIGEST_KEY: digest}
    await db.flush()
    return True


def _new(user: User, name: str) -> Project:
    return Project(id=str(uuid.uuid4()), name=name, config={}, is_active=True, source_type=PRIVATE_SOURCE_TYPE,
                   description="Your private Workspace. Only you can see it; platform admins cannot.",
                   is_system=False, access_mode=PRIVATE_ACCESS_MODE, owner_user_id=str(user.id))


async def _create(db: AsyncSession, user: User, name: str) -> Project:
    from .workspace_initialization import insert_new_workspace  # noqa: PLC0415

    project, owner_id = _new(user, name), str(user.id)
    membership = UserProject(user_id=owner_id, project_id=project.id, role=OWNER_ROLE, granted_by=owner_id,
                             granted_at=utc_now())
    await insert_new_workspace(db, project, membership=membership, actor_id=owner_id)
    # The first model grant is audited like a later change of the Workspace's models.
    db.add(AuditLog(user_id=owner_id, action="admin.workspace.models_updated", resource_type="workspace",
                    resource_id=project.id,
                    details={"before": None, "after": {"mode": "all_cleared"}, "source": "workspace_creation"}))
    await db.flush()
    return project


async def ensure_private_workspace(db: AsyncSession, user: User) -> Project:
    existing = await owned_private_workspace(db, str(user.id))
    if existing is not None:
        return existing
    if await owns_private_workspace(db, str(user.id)):
        # A parallel request of the same person may have committed it between the two reads: then it is visible now.
        existing = await owned_private_workspace(db, str(user.id))
        if existing is not None:
            return existing
        from ..data_access.read_filter import HiddenWorkspaceError  # noqa: PLC0415

        raise HiddenWorkspaceError(f"the private Workspace of {user.id}")
    try:
        project = await _create(db, user, _name(user))
    except IntegrityError:
        # A parallel request created it, or another project already has the name.
        existing = await owned_private_workspace(db, str(user.id))
        if existing is not None:
            return existing
        project = await _create(db, user, f"{_name(user)} · {uuid.uuid4().hex[:8]}")
    await sync_template_policy(db, project)
    return project


__all__ = [
    "DISPLAY_NAME", "OWNER_ROLE", "PRIVATE_ACCESS_MODE", "REASON_PRIVATE_WORKSPACE", "PrivateWorkspace",
    "ensure_private_workspace",
    "foreign_private", "foreign_private_filter", "hidden_private_ids", "is_private", "outside_foreign_private",
    "owned_private_workspace", "private_project", "private_role", "refuse_foreign_private",
    "refuse_foreign_private_session", "sync_template_policy", "template_policy", "without_foreign_private",
]
