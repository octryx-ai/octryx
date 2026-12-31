"""Agent runtime settings assembly from DB-backed system config."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.config_store.seat_generation import seat_generation_allowed
from app.services.system_config.runtime_sections import (
    artifact_store_settings,
    execution_runtime_settings,
    request_settings,
    security_analyzer_settings,
    session_workspace_settings,
    trace_limit_settings,
)
from app.services.system_config.runtime_values import load_agent_runtime_setting_values
from app.services.system_config.values import get_agent_default_model


async def get_agent_runtime_settings(db: AsyncSession) -> dict[str, Any]:
    raw = await load_agent_runtime_setting_values(db)
    return {
        "agent_default_model": await get_agent_default_model(db),
        **trace_limit_settings(raw),
        **request_settings(raw),
        **execution_runtime_settings(raw),
        **session_workspace_settings(raw),
        **security_analyzer_settings(raw),
        **artifact_store_settings(raw),
        "allow_seat_generation": await seat_generation_allowed(db),
    }
