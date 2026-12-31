"""The stored model choice per background task."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMModel
from ..config_contracts.task_models import TASK_MODELS_KEY, decode_task_models
from .values import get_system_config_value


async def load_task_models(db: AsyncSession) -> dict[str, str]:
    return decode_task_models(await get_system_config_value(db, TASK_MODELS_KEY))


async def task_model_id(db: AsyncSession, task: str) -> str:
    key = (await load_task_models(db)).get(task)
    if not key:
        return ""
    return str(
        (await db.execute(select(LLMModel.model_id).where(LLMModel.catalog_key == key))).scalar_one_or_none() or ""
    )


__all__ = ["load_task_models", "task_model_id"]
