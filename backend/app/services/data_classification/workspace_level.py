"""A Workspace's own level and the Instance default written into it once. An existing classification is never
overwritten, and a cleared one is not refilled."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, Project
from ..config_store.values import set_system_config_value
from ..data_policy_contract import (
    DATA_POLICY_CLASSIFICATION_CLEARED_FIELD,
    DATA_POLICY_CLASSIFICATION_FIELD,
    DATA_POLICY_CONFIG_KEY,
    declared_classification,
    normalized_classification,
)
from .instance_default import (
    INSTANCE_DEFAULT_CONFIG_KEY,
    INSTANCE_DEFAULT_NONE,
    SOURCE_UNSET,
    checked_classification,
    instance_default_for,
    remember_admin_default,
)
from .levels import level_registry
from .workspace_section import write_data_policy_section

DEFAULT_AUDIT_ACTION = "knowledge.workspace.data_classification_default"
INSTANCE_DEFAULT_AUDIT_ACTION = "admin.data_classification.default_updated"
WORKSPACE_CLASSIFICATION_AUDIT_ACTION = "admin.data_classification.workspace_updated"
_CONFIG_AUDIT_ACTION = "admin.project_config.updated"

SOURCE_WORKSPACE = "workspace"
SOURCE_INSTANCE_DEFAULT = "instance_default"


def _section(config: object) -> dict:
    section = config.get(DATA_POLICY_CONFIG_KEY) if isinstance(config, dict) else None
    if not isinstance(section, dict):
        return {}
    return {key: value for key, value in section.items()
            if key not in {DATA_POLICY_CLASSIFICATION_FIELD, DATA_POLICY_CLASSIFICATION_CLEARED_FIELD}}


def _declared(config: object) -> str:
    return declared_classification(config.get(DATA_POLICY_CONFIG_KEY) if isinstance(config, dict) else None)


def _may_default(config: object) -> bool:
    section = config.get(DATA_POLICY_CONFIG_KEY) if isinstance(config, dict) else None
    if section is None:
        return True
    if not isinstance(section, dict):
        return False  # a data_policy the gate cannot read stays as it is
    return not _declared(config) and not section.get(DATA_POLICY_CLASSIFICATION_CLEARED_FIELD)


async def _last_default(db: AsyncSession, project_id: str) -> tuple[str, datetime] | None:
    row = (
        await db.execute(
            select(AuditLog.details, AuditLog.created_at)
            .where(AuditLog.action == DEFAULT_AUDIT_ACTION, AuditLog.resource_id == project_id)
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    details = row.details if isinstance(row.details, dict) else {}
    return normalized_classification(details.get("classification")), row.created_at


async def takes_default_level(db: AsyncSession, project: Project) -> bool:
    return _may_default(project.config) and await _last_default(db, project.id) is None


def _default_audit(project_id: str, default: str, actor_id: str) -> AuditLog:
    return AuditLog(
        user_id=actor_id,
        action=DEFAULT_AUDIT_ACTION,
        resource_type="workspace",
        resource_id=project_id,
        details={"classification": default, "source": SOURCE_INSTANCE_DEFAULT},
    )


async def write_default_level(db: AsyncSession, project: Project, default: str, actor_id: str) -> None:
    await write_data_policy_section(
        db,
        project=project,
        section={**_section(project.config), DATA_POLICY_CLASSIFICATION_FIELD: default},
        actor_id=actor_id,
    )
    db.add(_default_audit(project.id, default, actor_id))


async def new_workspace_default(db: AsyncSession) -> str | None:
    default, _state, _source = await instance_default_for(db)
    return default


def stamp_new_workspace_default(db: AsyncSession, project: Project, default: str | None, actor_id: str) -> str | None:
    # A Workspace being created carries the default from its INSERT on. A separate write after the creation is a
    # read-then-write that SQLite refuses under parallel requests (a stale snapshot), and the refused write left the
    # creating request's transaction unusable for every later write.
    if default is None or not _may_default(project.config):
        return None
    config = dict(project.config or {})
    project.config = {**config, DATA_POLICY_CONFIG_KEY: {**_section(config), DATA_POLICY_CLASSIFICATION_FIELD: default}}
    db.add(_default_audit(project.id, default, actor_id))
    return default


async def _changed_by_settings_since(db: AsyncSession, project_id: str, since: datetime) -> bool:
    # A write that carried ``data_policy`` is the admin's own decision, even when it saves the default's value again.
    rows = (
        await db.execute(
            select(AuditLog.details).where(
                AuditLog.action == _CONFIG_AUDIT_ACTION,
                AuditLog.resource_id == project_id,
                AuditLog.created_at > since,
            )
        )
    ).scalars()
    for details in rows:
        if not isinstance(details, dict):
            continue
        patched = details.get("patched_keys")
        if isinstance(patched, list) and DATA_POLICY_CONFIG_KEY in patched:
            return True
        if _declared(details.get("before")) != _declared(details.get("after")):
            return True
    return False


async def workspace_classification_view(db: AsyncSession, project_id: str) -> dict[str, str | None]:
    config = (await db.execute(select(Project.config).where(Project.id == project_id))).scalar_one_or_none()
    declared = _declared(config)
    source = SOURCE_UNSET
    if declared:
        source = SOURCE_WORKSPACE
        last_default = await _last_default(db, project_id)
        if (
            last_default is not None
            and last_default[0] == declared
            and not await _changed_by_settings_since(db, project_id, last_default[1])
        ):
            source = SOURCE_INSTANCE_DEFAULT
    default, default_state, _default_source = await instance_default_for(db)
    return {
        "effective": declared if declared in level_registry() else None,
        "source": source,
        "instance_default": default,
        "instance_default_state": default_state,
    }


async def eligible_workspace_ids(db: AsyncSession) -> list[str]:
    projects = (await db.execute(select(Project).order_by(Project.id))).scalars().all()
    return [project.id for project in projects if await takes_default_level(db, project)]


async def set_instance_default(
    db: AsyncSession, *, classification: object, actor_id: str, apply_to_unclassified: bool
) -> dict[str, object]:
    # A Workspace's own value, a cleared classification or an unreadable ``data_policy`` is never touched.
    value = checked_classification(classification)
    before, _state, before_source = await instance_default_for(db)
    await set_system_config_value(
        db, key=INSTANCE_DEFAULT_CONFIG_KEY, value=value or INSTANCE_DEFAULT_NONE,
        description="Level for new Workspaces",
        )
    remember_admin_default(value)
    applied = 0
    if apply_to_unclassified and value is not None:
        for project_id in await eligible_workspace_ids(db):
            project = await db.get(Project, project_id)
            await write_default_level(db, project, value, actor_id)
            applied += 1
    db.add(
        AuditLog(
            user_id=actor_id,
            action=INSTANCE_DEFAULT_AUDIT_ACTION,
            resource_type="system_config",
            resource_id=INSTANCE_DEFAULT_CONFIG_KEY,
            details={"before": before, "before_source": before_source, "after": value,
                     "apply_to_unclassified": bool(apply_to_unclassified), "applied_count": applied},
        )
    )
    await db.flush()
    return {"classification": value, "applied_count": applied}


async def set_workspace_classification(
    db: AsyncSession, *, project: Project, classification: object, actor_id: str
) -> str | None:
    # Clearing is recorded as ``classification_cleared``, so no Instance default ever refills it.
    value = checked_classification(classification)
    before = _declared(project.config) or None
    await write_data_policy_section(
        db,
        project=project,
        section={**_section(project.config), DATA_POLICY_CLASSIFICATION_FIELD: value or ""},
        actor_id=actor_id,
    )
    db.add(
        AuditLog(
            user_id=actor_id,
            action=WORKSPACE_CLASSIFICATION_AUDIT_ACTION,
            resource_type="workspace",
            resource_id=project.id,
            details={"before": before, "after": value, "cleared": value is None},
        )
    )
    await db.flush()
    return value


__all__ = [
    "eligible_workspace_ids",
    "new_workspace_default",
    "set_instance_default",
    "set_workspace_classification",
    "stamp_new_workspace_default",
    "takes_default_level",
    "workspace_classification_view",
    "write_default_level",
]
