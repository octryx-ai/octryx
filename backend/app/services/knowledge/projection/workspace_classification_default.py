"""The Instance's default level on Knowledge enablement: written once, and never a reason for the enablement to fail."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project
from ...data_classification.instance_default import instance_default_for
from ...data_classification.workspace_level import takes_default_level, write_default_level

logger = logging.getLogger(__name__)


async def apply_instance_default_classification(db: AsyncSession, *, project_id: str, actor_id: str) -> str | None:
    project: Project | None = None
    try:
        async with db.begin_nested():
            default, _state, _source = await instance_default_for(db)
            if default is None:
                return None
            project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if project is None or not await takes_default_level(db, project):
                return None
            await write_default_level(db, project, default, actor_id)
    except Exception as error:  # noqa: BLE001 - enabling Knowledge must not fail on the default
        logger.warning(
            "Knowledge default data classification was not applied", extra={"error_class": type(error).__name__}
        )
        await _reload(db, project)
        return None
    return default


async def _reload(db: AsyncSession, project: Project | None) -> None:
    # The rolled-back savepoint expired the Workspace the caller holds; an attribute read would lazy-load in async code.
    if project is not None:
        await db.refresh(project)


__all__ = ["apply_instance_default_classification"]
