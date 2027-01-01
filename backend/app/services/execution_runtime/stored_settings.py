"""The execution runtime's own stored platform settings, read from their system configuration rows."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SystemConfig

# Setting name -> the row the platform settings page writes it to.
STORED_SETTING_KEYS: dict[str, str] = {
    "execution_runtime_provider": "agent.execution_runtime_provider",
    "execution_runtime_docker_image": "agent.execution_runtime_docker_image",
    "execution_runtime_docker_network_mode": "agent.execution_runtime_docker_network_mode",
    "execution_runtime_allow_host_fallback": "agent.execution_runtime_allow_host_fallback",
    "execution_runtime_sandbox_mode": "agent.execution_runtime_sandbox_mode",
    "execution_runtime_docker_memory_mb": "agent.execution_runtime_docker_memory_mb",
    "execution_runtime_docker_pids_limit": "agent.execution_runtime_docker_pids_limit",
}


async def load_stored_runtime_settings(db: AsyncSession) -> dict[str, Any]:
    # The stored settings only: a missing row is a missing key, an emptied row stays an empty (invalid) value.
    rows = await db.execute(
        select(SystemConfig.key, SystemConfig.value).where(SystemConfig.key.in_(STORED_SETTING_KEYS.values())))
    stored = {key: str(value or "").strip() for key, value in rows.all()}
    settings: dict[str, Any] = {name: stored[key] for name, key in STORED_SETTING_KEYS.items() if key in stored}
    if settings.get("execution_runtime_sandbox_mode", "").lower() == "hard":
        # A hard platform sandbox switches the inherited fallback off, also for a project that relaxes the sandbox.
        settings["execution_runtime_allow_host_fallback"] = False
    return settings


__all__ = ["STORED_SETTING_KEYS", "load_stored_runtime_settings"]
