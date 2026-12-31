"""A read-only plan turn stays read-only whatever mode its engine's hooks report: Codex reports none, and a read-only
child must never leave plan mode. A Claude Code plan the person approves still leaves it (``ExitPlanMode``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob, Session
from ..session_contracts.child_limits import READ_ONLY_MODE


async def gateway_job(db: AsyncSession, session: Session) -> DeviceJob | None:
    # Stamped by the platform when the engine registered, for the job's own owner only (``stamp_gateway_session``).
    from ..device_contracts.jobs import GATEWAY_JOB_KEY  # noqa: PLC0415

    job_id = str(dict(session.metadata_ or {}).get(GATEWAY_JOB_KEY) or "")
    return await db.get(DeviceJob, job_id) if job_id else None


async def with_job_mode(db: AsyncSession, session: Session, hook_input: dict[str, Any]) -> dict[str, Any]:
    from ..session_contracts.child_tasks import child_task  # noqa: PLC0415
    from .engine_keys import ENGINE_CODEX, SESSION_ENGINE_KEY  # noqa: PLC0415

    job = await gateway_job(db, session)
    if job is None or job.turn_permission_mode != READ_ONLY_MODE:
        return hook_input
    codex = dict(session.metadata_ or {}).get(SESSION_ENGINE_KEY) == ENGINE_CODEX
    if codex or (child_task(await db.get(Session, job.session_id)) or {}).get("read_only"):
        return {**hook_input, "permission_mode": READ_ONLY_MODE}
    return hook_input


__all__ = ["gateway_job", "with_job_mode"]
