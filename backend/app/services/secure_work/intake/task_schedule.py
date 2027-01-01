"""Schedule a generic Work import independently of the source package."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Scheduler, Task, User, WorkItemSyncConfig
from ....models.project.task import TASK_DEFINITION_BINDING
from .registry import GENERIC_SYNC_TASK_TYPE
from .schedule import PRESET_CRONS, cron_of


async def sync_task(db: AsyncSession, row: WorkItemSyncConfig) -> Task | None:
    tasks = (await db.execute(select(Task).where(Task.task_type == GENERIC_SYNC_TASK_TYPE))).scalars().all()
    return next((task for task in tasks if (task.config or {}).get("sync_config_id") == row.id), None)


async def schedule(db: AsyncSession, row: WorkItemSyncConfig, user: User, *, label: str) -> Task:
    task = await sync_task(db, row)
    if task is None:
        task = Task(name=f"{label} intake · {row.name}", task_type=GENERIC_SYNC_TASK_TYPE,
                    agent_type="operations", project_id=row.project_id, owner_id=user.id, config={},
                    dispatch_binding=TASK_DEFINITION_BINDING)
        db.add(task)
    task.config = {"sync_config_id": row.id, "local_execution": "deterministic", "requires_worker": False,
                   "required_domain": row.source_type}
    cron = cron_of(dict(row.sync_options_json or {}).get("schedule") or {}) if row.is_active else None
    task.is_active = cron is not None
    await db.flush()
    scheduler = (await db.execute(select(Scheduler).where(Scheduler.task_id == task.id))).scalars().first()
    if scheduler is None:
        scheduler = Scheduler(name=f"{label} intake · {row.name}", task_id=task.id, owner_id=user.id,
                              cron_expression="")
        db.add(scheduler)
    scheduler.cron_expression = cron or PRESET_CRONS["every_15_min"]
    scheduler.is_active = cron is not None
    await db.flush()
    return task
