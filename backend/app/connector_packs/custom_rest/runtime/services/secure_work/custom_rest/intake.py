"""Saving, scheduling and running a Custom REST intake."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AuditLog, Task, User, WorkItemSyncConfig
from ...rest_connector.common import is_read_operation
from ...rest_connector.intake_listing import acting_role, operation_of, resolve_list
from ..intake import pipeline, task_schedule
from ..intake.errors import IntakeSourceError
from ..intake.runs import TRIGGER_MANUAL
from ..intake.task_schedule import sync_task as sync_task
from ..sync_policy import SOURCE_SYNC_MODE_KEY
from .config import SOURCE_TYPE, refused
from .records import RECORDS

CONFIG_AUDIT_ACTION = "secure_work.custom_rest_intake.configured"


def _refused_from(error: IntakeSourceError, field: str):  # noqa: ANN202 - an HTTPException
    return refused(field, str(error).split(": ", 1)[-1], code=error.code)


async def check_config(db: AsyncSession, project_id: str, definition_key: str, config: Mapping[str, Any]) -> None:
    try:
        definition, operation = await resolve_list(db, project_id, definition_key, config["operation"])
        acting_role(operation, config["role"], project_id)
    except IntakeSourceError as error:
        raise _refused_from(error, "what.role" if "role" in error.code else "what.operation") from None
    write_back = config.get("write_back")
    if write_back:
        target = await operation_of(db, definition, write_back["operation"])
        if target is None or is_read_operation(target.method, bool(target.read_only)):
            raise refused("how.write_back.operation", "must be an enabled write operation of the same API",
                          code="custom_rest_write_back_operation_invalid")


def _stored(row: WorkItemSyncConfig, config: Mapping[str, Any]) -> None:
    row.filters_json = {"operation": config["operation"], "role": config["role"], "arguments": config["arguments"]}
    row.field_mapping_json = {"fields": config["fields"], "state_mapping": config["state_mapping"],
                              "closed_statuses": config["closed_statuses"]}
    kept = {key: value for key, value in dict(row.sync_options_json or {}).items()
            if key.startswith("automation_") or key == SOURCE_SYNC_MODE_KEY}  # the intake's own (``intake/setup``)
    row.sync_options_json = {**kept, **{key: config[key] for key in ("schedule", "max_items", "max_pages",
                                                                     "auto_analyze_new", "write_back")}}


async def put_intake(db: AsyncSession, *, project_id: str, definition_key: str, name: str, config: Mapping[str, Any],
                     user: User, row: WorkItemSyncConfig | None) -> WorkItemSyncConfig:
    await check_config(db, project_id, definition_key, config)
    if row is None:
        row = WorkItemSyncConfig(name=name[:220], project_id=project_id, source_type=SOURCE_TYPE,
                                 source_instance=definition_key, connection_id=definition_key, created_by=user.id,
                                 is_active=False)
        db.add(row)
    row.name = name[:220]
    _stored(row, config)
    row.updated_by = user.id
    await db.flush()
    await schedule(db, row, user)
    db.add(AuditLog(user_id=user.id, action=CONFIG_AUDIT_ACTION, resource_type="work_item_sync_config",
                    project_id=row.project_id,
                    resource_id=row.id, details={"project_id": project_id, "definition": definition_key,
                                                 "operation": config["operation"], "role": config["role"],
                                                 "schedule": config["schedule"]["preset"]}))
    await db.flush()
    return row


async def schedule(db: AsyncSession, row: WorkItemSyncConfig, user: User) -> Task:
    return await task_schedule.schedule(db, row, user, label="Custom REST")


async def run_intake(db: AsyncSession, *, row: WorkItemSyncConfig, user: User, dry_run: bool,
                     trigger: str = TRIGGER_MANUAL) -> dict[str, Any]:
    return await pipeline.run_intake(db, source=RECORDS, row=row, user=user, dry_run=dry_run, trigger=trigger)


__all__ = ["CONFIG_AUDIT_ACTION", "check_config", "put_intake", "run_intake", "schedule", "sync_task"]
