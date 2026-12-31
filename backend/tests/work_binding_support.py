"""Binds a Work item to an active intake, which every external Work write requires."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from sqlalchemy import select

from app.models import Project, User, WorkItem, WorkItemSyncConfig

EXECUTE = {"sync_mode": "execute"}


async def bind_to_intake(db, item: WorkItem, *, options: dict | None = None) -> WorkItemSyncConfig:
    # ``options`` without a ``sync_mode`` leaves the write-back decision to the workflow.
    if item.project_id is None:
        project = Project(name=f"bound-{uuid.uuid4().hex[:8]}", config={})
        db.add(project)
        await db.flush()
        item.project_id = project.id
    creator = await db.scalar(select(User.id).where(User.username == "admin"))
    intake = WorkItemSyncConfig(name="intake", project_id=item.project_id, source_type=item.source_type,
                                source_instance=item.source_instance, sync_options_json=options or {},
                                is_active=True, created_by=creator)
    db.add(intake)
    await db.flush()
    item.sync_config_id = intake.id
    db.add(item)
    await db.flush()
    return intake


def unstored_bound_item(**fields) -> SimpleNamespace:
    # For a driver called without a database: the same binding, held as plain attributes.
    binding = {"project_id": "p1", "source_type": "jira", "source_instance": "default"}
    intake = SimpleNamespace(**binding, is_active=True, sync_options_json={})
    return SimpleNamespace(**{**binding, "title": "T", "id": "w1", "sync_config_id": "c1", "sync_config": intake,
                              **fields})


__all__ = ["EXECUTE", "bind_to_intake", "unstored_bound_item"]
