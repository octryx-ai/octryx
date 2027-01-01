"""May this device save its turn's work in progress right now? Every condition of the turn is read again at the time of
the request, because a stop, a handover or a lost right can land while the turn runs. Reads only."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob, Project, Session, User, UserDevice, WorkflowRun
from ..access_control import get_project_role_for_user
from ..agent_gateway.role_modes import CEILING_READ_ONLY, role_ceiling, role_ceilings
from ..data_access.new_work_hold import HELD_CODE, new_work_held
from ..devices.device_policy import device_run_decision
from ..devices.dispatch_gate import REASON_PROFILE_UNAVAILABLE, folder_allowlisted, normalized_folder
from ..devices.job_state import STATUS_RUNNING
from ..devices.jobs import thread_job
from ..devices.runner_pool import is_pool_runner, on_required_runtime, pool_allowed
from ..session_contracts.access import require_session_access
from .access import run_access
from .records import active_run_for_session
from .states import STATUS_PAUSED

REASON_NOT_ASSIGNED = "device_not_assigned"
REASON_TURN_NOT_ACTIVE = "turn_not_active"
REASON_SESSION_NOT_ACTIVE = "session_not_active"
REASON_RUN_NOT_ACTIVE = "workflow_run_not_active"
REASON_WORKSPACE_MISMATCH = "workspace_mismatch"
REASON_WORKSPACE_INACTIVE = "workspace_inactive"
REASON_WRITE_NOT_PERMITTED = "write_not_permitted"
# A state that ended or is held; every other refusal is a missing right.
STATE_REASONS = frozenset({REASON_TURN_NOT_ACTIVE, REASON_SESSION_NOT_ACTIVE, REASON_RUN_NOT_ACTIVE, HELD_CODE})


@dataclass(frozen=True, slots=True)
class WipPermission:
    reason: str = ""
    workflow_run_id: str = ""
    turn_id: str = ""

    @property
    def allowed(self) -> bool:
        return not self.reason


async def _assignment_refusal(db: AsyncSession, device: UserDevice, job: DeviceJob, thread: Session) -> str:
    if await is_pool_runner(db, device):
        admitted = on_required_runtime(device) and await pool_allowed(db, job.workspace_id)
    else:  # a person's device runs only its owner's turns in its owner's threads
        admitted = device.owner_user_id == job.owner_user_id == thread.user_id
    return "" if admitted else REASON_NOT_ASSIGNED


async def _person_may_write(db: AsyncSession, job: DeviceJob, run: WorkflowRun, project: Project) -> bool:
    person = await db.get(User, job.owner_user_id, populate_existing=True)
    if person is None or not person.is_active or job.turn_permission_mode == "plan":
        return False
    role = await get_project_role_for_user(db, person.id, project.id)
    if role_ceiling(role, role_ceilings(project)) == CEILING_READ_ONLY or await run_access(db, run, person) != "write":
        return False
    try:
        await require_session_access(db, session_id=job.session_id, user_id=person.id, require_write=True)
    except HTTPException:
        return False
    return True


async def _device_refusal(db: AsyncSession, device: UserDevice, job: DeviceJob) -> str:
    folder = normalized_folder(job.folder)
    policy = await device_run_decision(
        db, user_id=job.owner_user_id, device=device, workspace_id=job.workspace_id, profile=job.profile,
        session_id=job.session_id,
        folder_allowlisted=bool(folder) and folder_allowlisted(folder, list(device.folders or [])))
    if not policy.allowed:
        return policy.reason
    return "" if job.profile in (device.profiles or []) else REASON_PROFILE_UNAVAILABLE


async def wip_permission(db: AsyncSession, device: UserDevice, job_id: str) -> WipPermission | None:
    # None: no such job on this device; the caller tells nobody whether it exists elsewhere.
    job = await db.get(DeviceJob, job_id, populate_existing=True)
    if job is None or job.device_id != device.id:
        return None
    latest = await thread_job(db, job.session_id)
    if (job.status != STATUS_RUNNING or job.turn_state != "accepted" or not job.turn_id or job.stop_state is not None
            or latest is None or latest.id != job.id):
        return WipPermission(REASON_TURN_NOT_ACTIVE)
    thread = await db.get(Session, job.session_id, populate_existing=True)
    if thread is None or thread.status == "archived":
        return WipPermission(REASON_SESSION_NOT_ACTIVE)
    run = await active_run_for_session(db, thread.id)
    if run is None or run.status == STATUS_PAUSED:
        return WipPermission(REASON_RUN_NOT_ACTIVE)
    if not job.workspace_id or {thread.project_id, run.project_id} != {job.workspace_id}:
        return WipPermission(REASON_WORKSPACE_MISMATCH)
    project = await db.get(Project, job.workspace_id, populate_existing=True)
    if project is None or not project.is_active:
        return WipPermission(REASON_WORKSPACE_INACTIVE)
    # The emergency stop is read last: it is the answer most likely to change while the others are read.
    reason = await _refused_right(db, device, job, thread, run, project)
    if not reason and await new_work_held(db, job.workspace_id, person_id=job.owner_user_id):
        reason = HELD_CODE
    return WipPermission(reason) if reason else WipPermission("", run.id, job.turn_id)


async def _refused_right(db: AsyncSession, device: UserDevice, job: DeviceJob, thread: Session, run: WorkflowRun,
                         project: Project) -> str:
    if not await _person_may_write(db, job, run, project):
        return REASON_WRITE_NOT_PERMITTED
    return await _assignment_refusal(db, device, job, thread) or await _device_refusal(db, device, job)


__all__ = ["STATE_REASONS", "WipPermission", "wip_permission"]
