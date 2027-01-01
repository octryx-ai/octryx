"""Read and write ``Project.config``; the caller brings the normalizer of the sections it writes."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..audit_trail.config_changes import record_admin_config_audit

# Called as ``normalize(key, value, stored)`` with the value after the merge; returns what is stored, or raises.
SectionNormalizer = Callable[[str, Any, Any], Any]


async def load_config_project(db: AsyncSession, project_id: str) -> Project:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def project_config_payload(project: Project) -> dict[str, Any]:
    return {"id": project.id, "name": project.name, "config": _stored_config(project)}


async def get_project_config_payload(db: AsyncSession, *, project_id: str) -> dict[str, Any]:
    return project_config_payload(await load_config_project(db, project_id))


async def write_project_config(
    db: AsyncSession,
    *,
    project: Project,
    patch: Mapping[str, Any],
    actor_user_id: str,
    normalize: SectionNormalizer,
    replace_keys: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    # Merge ``patch`` one level deep (``replace_keys`` replace the stored section) and audit it; never commits.
    previous = _stored_config(project)
    current = dict(previous)
    for key, value in patch.items():
        stored = current.get(key)
        if isinstance(value, dict) and isinstance(stored, dict) and key not in replace_keys:
            value = {**stored, **value}
        current[key] = normalize(key, value, stored)

    project.config = current
    record_admin_config_audit(
        db,
        actor_user_id=actor_user_id,
        action="admin.project_config.updated",
        resource_type="project_config",
        resource_id=project.id,
        project_id=project.id,
        before=previous,
        after=current,
        # The keys this write carried, also when a value is saved unchanged (an explicit admin decision).
        details={"project_id": project.id, "project_name": project.name, "patched_keys": sorted(patch)},
    )
    return current


async def write_config_section(
    db: AsyncSession,
    *,
    project: Project,
    key: str,
    value: Any,
    actor_user_id: str,
    normalize: Callable[[Any], Any],
    replace: bool = False,
) -> dict[str, Any]:
    # The write of one section by its owner, whose fixed ``key`` is never a connection key; the same merge and audit.
    return await write_project_config(
        db,
        project=project,
        patch={key: value},
        actor_user_id=actor_user_id,
        normalize=lambda _key, merged, _stored: normalize(merged),
        replace_keys=frozenset({key}) if replace else frozenset(),
    )


def _stored_config(project: Project) -> dict[str, Any]:
    return dict(project.config or {}) if isinstance(project.config, dict) else {}


__all__ = [
    "SectionNormalizer",
    "get_project_config_payload",
    "load_config_project",
    "project_config_payload",
    "write_config_section",
    "write_project_config",
]
