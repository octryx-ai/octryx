"""Row facts of the chat sidebar beyond the transcript: the device a thread runs on and its linked task run."""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob, TaskRun, UserDevice
from ...models import Session as AgentSession
from ...services.agent_gateway.engine_keys import ENGINE_CLAUDE_CODE, ENGINES

__all__ = ["load_device_targets", "load_task_run_map"]


async def _newest_jobs(db: AsyncSession, session_ids: set[str]) -> dict[str, tuple[str, str]]:
    rows = (
        await db.execute(
            select(DeviceJob.session_id, DeviceJob.engine, DeviceJob.model)
            .where(DeviceJob.session_id.in_(session_ids))
            .order_by(DeviceJob.created_at.desc())
        )
    ).all()
    newest: dict[str, tuple[str, str]] = {}
    for session_id, engine, model in rows:
        newest.setdefault(str(session_id), (str(engine or ""), str(model or "")))
    return newest


async def load_device_targets(db: AsyncSession, sessions: list[AgentSession]) -> dict[str, dict[str, str | None]]:
    device_by_session: dict[str, str] = {}
    recorded: dict[str, dict[str, Any]] = {}
    for session in sessions:
        target = (session.metadata_ or {}).get("execution_target")
        if isinstance(target, dict) and target.get("kind") == "device" and target.get("device_id"):
            device_by_session[session.id] = str(target["device_id"])
            recorded[session.id] = target
    if not device_by_session:
        return {}
    rows = (
        await db.execute(
            select(UserDevice.id, UserDevice.name, UserDevice.owner_user_id).where(
                UserDevice.id.in_(set(device_by_session.values()))
            )
        )
    ).all()
    devices = {str(device_id): (str(name or ""), str(owner or "")) for device_id, name, owner in rows}
    owners = {session.id: session.user_id for session in sessions}
    jobs = await _newest_jobs(db, set(device_by_session))
    targets: dict[str, dict[str, str | None]] = {}
    for session_id, device_id in device_by_session.items():
        name, owner = devices.get(device_id, ("", ""))
        if name and owner == owners.get(session_id):
            engine, reported = jobs.get(session_id, ("", ""))
            target = recorded[session_id]
            targets[session_id] = {
                "kind": "device", "device_name": name,
                "engine": engine if engine in ENGINES else ENGINE_CLAUDE_CODE,
                "profile": str(target.get("profile") or "") or None,
                "model": reported or str(target.get("model") or "") or None,
            }
            if target.get("model_requested"):  # the Workspace's ``nearest`` replaced the model asked for
                targets[session_id]["model_requested"] = str(target["model_requested"])
    return targets


async def load_task_run_map(
    db: AsyncSession,
    sessions: list[AgentSession],
) -> tuple[dict[str, TaskRun], dict[str, TaskRun]]:
    session_ids = [session.id for session in sessions if session.id]
    task_run_ids = {str((session.metadata_ or {}).get("task_run_id") or "").strip() for session in sessions} - {""}
    clauses = []
    if task_run_ids:
        clauses.append(TaskRun.id.in_(task_run_ids))
    if session_ids:
        clauses.append(TaskRun.session_id.in_(session_ids))
    if not clauses:
        return {}, {}
    query = select(TaskRun).where(or_(*clauses)).order_by(TaskRun.started_at.desc())
    task_runs = (await db.execute(query)).scalars().all()

    # A run the scheduler marked stale at startup stands for its thread only when there is no other.
    latest_by_session_id: dict[str, TaskRun] = {}
    fallback_by_session_id: dict[str, TaskRun] = {}
    for task_run in task_runs:
        session_id = str(task_run.session_id or "").strip()
        if not session_id:
            continue
        fallback_by_session_id.setdefault(session_id, task_run)
        if (task_run.error or "").strip() != "Marked stale after scheduler startup":
            latest_by_session_id.setdefault(session_id, task_run)
    return {task_run.id: task_run for task_run in task_runs}, {**fallback_by_session_id, **latest_by_session_id}
