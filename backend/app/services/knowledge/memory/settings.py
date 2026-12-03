"""The Workspace's Memory settings, stored on its own project row. Never read from the merged turn configuration, which
agent-writable entries reach."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ....models import Project

MEMORY_POLICY_KEY = "knowledge_memory_policy"
AUTOMATIC_CAPTURE = "automatic_capture"


def automatic_capture_of(config: object) -> bool:
    policy = config.get(MEMORY_POLICY_KEY) if isinstance(config, dict) else None
    # Only an explicit boolean true enables it; anything else is the default, off.
    return isinstance(policy, dict) and policy.get(AUTOMATIC_CAPTURE) is True


async def automatic_capture_enabled(db: AsyncSession, project_id: str | None) -> bool:
    if not project_id:
        return False
    config = (await db.execute(select(Project.config).where(Project.id == project_id))).scalar_one_or_none()
    return automatic_capture_of(config)


async def set_automatic_capture(db: AsyncSession, project_id: str, *, enabled: bool) -> None:
    project = await db.get(Project, project_id)
    if project is None:
        return
    config = dict(project.config or {})
    policy = dict(config.get(MEMORY_POLICY_KEY) or {}) if isinstance(config.get(MEMORY_POLICY_KEY), dict) else {}
    policy[AUTOMATIC_CAPTURE] = bool(enabled)
    config[MEMORY_POLICY_KEY] = policy
    project.config = config
    flag_modified(project, "config")
    await db.flush()


__all__ = [
    "MEMORY_POLICY_KEY",
    "automatic_capture_enabled",
    "automatic_capture_of",
    "set_automatic_capture",
]
