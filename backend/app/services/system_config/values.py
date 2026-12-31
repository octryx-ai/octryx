"""Typed readers of single settings; the stored values themselves live in ``config_store``."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.config_contracts.bounds import bounded_float as bounded_float
from app.services.config_contracts.bounds import bounded_int as bounded_int
from app.services.config_contracts.worker_trust import DEFAULT_TRUST_DELTAS
from app.services.config_store.runtime_targets import order_targets
from app.services.config_store.values import get_system_config_value as get_system_config_value
from app.services.config_store.values import set_system_config_value as set_system_config_value
from app.services.system_config.constants import (
    AGENT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS_KEY,
    AGENT_WORKER_TRUST_DELTA_CORRECT_ESCALATION_KEY,
    AGENT_WORKER_TRUST_DELTA_FAILURE_KEY,
    AGENT_WORKER_TRUST_DELTA_HUMAN_APPROVED_KEY,
    AGENT_WORKER_TRUST_DELTA_HUMAN_OVERRIDDEN_KEY,
    AGENT_WORKER_TRUST_DELTA_SUCCESS_KEY,
    AGENT_WORKER_TRUST_DELTA_UNNECESSARY_ESCALATION_KEY,
    DEFAULT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS,
)

AGENT_DEFAULT_MODE_KEY = "agent.default_mode"


async def get_agent_default_model(db: AsyncSession) -> str:
    """The platform default model: #1 of the platform order (empty when no runtime target is active)."""
    targets = await order_targets(db)
    return str(targets[0].model_id) if targets else ""


async def get_agent_default_mode_key(db: AsyncSession) -> str:
    from ...agent.runtime_defaults import DEFAULT_AGENT_MODE_KEY

    raw_value = await get_system_config_value(db, AGENT_DEFAULT_MODE_KEY)
    normalized = str(raw_value or "").strip().lower()
    return normalized or DEFAULT_AGENT_MODE_KEY


async def get_disk_hygiene_office_import_stale_min_age_hours(db: AsyncSession) -> int:
    return bounded_int(
        await get_system_config_value(db, AGENT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS_KEY),
        default=DEFAULT_DISK_HYGIENE_OFFICE_IMPORT_STALE_MIN_AGE_HOURS,
        minimum=1,
        maximum=24 * 30,
    )


async def get_worker_trust_deltas(db: AsyncSession) -> dict[str, float]:
    return {
        "success": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_SUCCESS_KEY),
            default=DEFAULT_TRUST_DELTAS["success"],
            minimum=-1.0,
            maximum=1.0,
        ),
        "failure": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_FAILURE_KEY),
            default=DEFAULT_TRUST_DELTAS["failure"],
            minimum=-1.0,
            maximum=1.0,
        ),
        "unnecessary_escalation": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_UNNECESSARY_ESCALATION_KEY),
            default=DEFAULT_TRUST_DELTAS["unnecessary_escalation"],
            minimum=-1.0,
            maximum=1.0,
        ),
        "correct_escalation": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_CORRECT_ESCALATION_KEY),
            default=DEFAULT_TRUST_DELTAS["correct_escalation"],
            minimum=-1.0,
            maximum=1.0,
        ),
        "human_overridden": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_HUMAN_OVERRIDDEN_KEY),
            default=DEFAULT_TRUST_DELTAS["human_overridden"],
            minimum=-1.0,
            maximum=1.0,
        ),
        "human_approved": bounded_float(
            await get_system_config_value(db, AGENT_WORKER_TRUST_DELTA_HUMAN_APPROVED_KEY),
            default=DEFAULT_TRUST_DELTAS["human_approved"],
            minimum=-1.0,
            maximum=1.0,
        ),
    }
