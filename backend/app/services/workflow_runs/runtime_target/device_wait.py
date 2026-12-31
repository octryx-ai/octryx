"""A run whose device cannot take its turn now waits ``waiting_for_device`` and goes on when the device can."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....time_utils import utc_now
from ..records import record_event
from ..states import EVENT_RESUMED, EVENT_WAITING, STATUS_RUNNING, STATUS_WAITING, WAITING_DEVICE
from .target import stored_target, target_label

logger = logging.getLogger(__name__)

# A phase turn that failed on a temporary model service error waits briefly, then runs once more by itself.
REASON_MODEL_RETRY = "model_service_retry"
# A phase turn the launcher refused because it could not reach the platform is offered once more after the same wait.
REASON_PLATFORM_RETRY = "platform_retry"
# The device refusals a run waits out (anything else is a configuration problem the continuation records).
# folder_busy: another run took the folder while this one only watched its pull request (``folder_lock``).
REASON_FOLDER_BUSY = "folder_busy"
# A phase turn the model gateway (LiteLLM) could not serve waits until it answers again (``octryx.gateway_wait``).
REASON_MODEL_GATEWAY = "model_gateway_down"
WAITABLE_REASONS = frozenset({"device_offline", "device_paused", "device_busy", REASON_MODEL_RETRY,
                              REASON_PLATFORM_RETRY, REASON_FOLDER_BUSY, REASON_MODEL_GATEWAY})
_WHY = {
    "device_offline": "is offline",
    "device_paused": "is paused",
    "device_busy": "already runs as many jobs as it allows",
    REASON_MODEL_RETRY: "got a temporary error from the model service",
    REASON_PLATFORM_RETRY: "could not reach the platform to start the turn",
    REASON_FOLDER_BUSY: "has the run's folder in use by another run",
    REASON_MODEL_GATEWAY: "could not reach the model gateway (LiteLLM)",
}
_WHAT_TO_DO = {
    "device_offline": "Start it (octryx-claude device start) — the run continues by itself once it connects",
    "device_paused": "Resume it in My settings → Devices or on the device — the run continues by itself",
    "device_busy": "The run continues by itself when one of its jobs finishes",
    REASON_MODEL_RETRY: "The phase runs once more by itself in about a minute",
    REASON_PLATFORM_RETRY: "The turn is offered once more by itself in about a minute",
    REASON_FOLDER_BUSY: "The run continues by itself once that run ends or only watches its pull request",
    REASON_MODEL_GATEWAY: "The phase runs once more by itself once the model gateway answers (Admin › Models shows "
                          "its state); after 30 minutes the run pauses",
}


def waiting_question(target: dict[str, Any] | None, reason: str) -> str:
    return (f"Waiting for the device {target_label(target)}: it {_WHY.get(reason, 'cannot take the turn')}. "
            f"{_WHAT_TO_DO.get(reason, 'The run continues by itself once it can')}, or switch the run's runtime.")


def wait_for_device(db: AsyncSession, run: WorkflowRun, *, node_id: str, reason: str,
                    thread_target: dict[str, Any] | None = None, retry_after: str | None = None) -> None:
    target = stored_target(run) or {**dict(thread_target or {}), "kind": "device"}
    state = dict(run.node_state or {})
    previous = dict(state.get("waiting") or {})
    run.status, run.waiting_kind = STATUS_WAITING, WAITING_DEVICE
    run.node_state = {**state, "waiting": {
        "kind": WAITING_DEVICE, "title": "Waiting for the device", "reason": reason,
        "device_id": (target or {}).get("device_id"), "question": waiting_question(target, reason),
        "since": previous.get("since") or utc_now().isoformat(),
        **({"retry_after": retry_after} if retry_after else {})}}
    if previous.get("kind") != WAITING_DEVICE or previous.get("reason") != reason:
        record_event(db, run, EVENT_WAITING, node_id=node_id,
                     detail={"waiting_kind": WAITING_DEVICE, "reason": reason,
                             "device_id": (target or {}).get("device_id")})


# A refusal that waiting cannot fix (configuration, policy): the run waits with the reason and what to do, and is not
# resumed by the device's channel (``resume_for_device`` only resumes ``WAITABLE_REASONS``); changing where the run
# executes (``runtime_target.switch``) continues it.
_REFUSED_WHAT_TO_DO = {
    "content_requires_governed": "The conversation contains sensitive data: choose the governed profile for this "
                                 "device under 'Change where the run executes'",
    "device_runs_disabled": "Device runs are switched off for this Workspace: an admin switches them on, or choose "
                            "Server under 'Change where the run executes'",
    "device_profile_not_allowed": "This profile is not allowed in the Workspace: choose another profile or Server",
    "folder_not_allowlisted": "Allow the folder on the device (octryx-claude device folders add <folder>), or "
                              "choose another folder",
    "alert_turn_not_permitted": "The alert's automation identity may run only the read-only phases of its own "
                                "delivery: check that the webhook, its Action and the Action's owner are active and "
                                "unchanged, then send the alert again",
    "inactive_identity": "The account this run's thread belongs to is inactive: an admin activates it, or someone "
                         "with write access takes the run over",
    "run_read_only": "The account this run's thread belongs to may only read the run: its requester, the Work item "
                     "owner or an admin takes it over",
}


def wait_refused(db: AsyncSession, run: WorkflowRun, *, node_id: str, reason: str,
                 thread_target: dict[str, Any] | None = None) -> None:
    target = stored_target(run) or {**dict(thread_target or {}), "kind": "device"}
    state = dict(run.node_state or {})
    what = _REFUSED_WHAT_TO_DO.get(reason, "Choose another place under 'Change where the run executes'")
    run.status, run.waiting_kind = STATUS_WAITING, WAITING_DEVICE
    run.node_state = {**state, "waiting": {
        "kind": WAITING_DEVICE, "title": "The device cannot take this step", "reason": reason, "refused": True,
        "device_id": (target or {}).get("device_id"),
        "question": f"{target_label(target)} cannot take this step ({reason.replace('_', ' ')}). {what}.",
        "since": utc_now().isoformat()}}
    record_event(db, run, EVENT_WAITING, node_id=node_id,
                 detail={"waiting_kind": WAITING_DEVICE, "reason": reason, "refused": True,
                         "device_id": (target or {}).get("device_id")})


def leave_waiting(db: AsyncSession, run: WorkflowRun, *, cause: str) -> None:
    state = dict(run.node_state or {})
    state.pop("waiting", None)
    run.status, run.waiting_kind, run.node_state = STATUS_RUNNING, None, state
    record_event(db, run, EVENT_RESUMED, node_id=run.current_node_id, detail={"from": WAITING_DEVICE, "cause": cause})


def _not_yet(retry_after: Any) -> bool:
    from datetime import datetime

    try:
        return bool(retry_after) and datetime.fromisoformat(str(retry_after)) > utc_now()
    except ValueError:
        return False


async def _bounded_gateway_wait(db: AsyncSession, run: WorkflowRun) -> None:
    from ..octryx.gateway_wait import paused_after_waiting
    from ..records import lock_run

    run = await lock_run(db, run)
    if run.status == STATUS_WAITING and run.waiting_kind == WAITING_DEVICE:
        await paused_after_waiting(db, run)


def _gateway_down() -> bool:
    from ...model_gateway.health import bundled_down

    return bundled_down()


async def _replace_offline_runner(db: AsyncSession, run: WorkflowRun, device: Any) -> bool:
    from ....models import User, UserDevice
    from ...devices.hub import device_hub
    from ...devices.model_origin import DEFAULT, model_origin
    from ...devices.runner_pool import is_pool_runner
    from ..access import run_access
    from ..records import WorkflowRunError, lock_run
    from .switch import change_runtime

    target = stored_target(run) or {}
    if not target.get("pool") or target.get("profile") == "seat" or not await is_pool_runner(db, device):
        return False
    run = await lock_run(db, run)
    waiting = dict((run.node_state or {}).get("waiting") or {})
    if (run.status != STATUS_WAITING or run.waiting_kind != WAITING_DEVICE or waiting.get("refused")
            or waiting.get("reason") != "device_offline" or _not_yet(waiting.get("retry_after"))
            or stored_target(run) != target or waiting.get("device_id") != target.get("device_id")):
        return False
    old = await db.get(UserDevice, target["device_id"], populate_existing=True)
    if old is not None and device_hub.reachable(old):
        return False
    owner = await db.get(User, run.requested_by) if run.requested_by else None
    if not owner or not owner.is_active or await run_access(db, run, owner) != "write":
        return False
    # Reuse the policy, folder, preparation and session checks of an explicit switch.
    try:
        # The pool's own default is chosen anew: asking for it by name would turn it into a person's choice.
        model = "" if model_origin(target) == DEFAULT else target.get("model")
        await change_runtime(db, run, user=owner, raw={"kind": "server", "model": model})
    except WorkflowRunError:
        if run.status != STATUS_WAITING or stored_target(run) != target:
            raise  # the run's savepoint rolls back a partially applied switch
        return False
    return True


async def _resume_waiting_run(db: AsyncSession, run_id: str, device_id: str) -> bool:
    from ....models import UserDevice
    from ..octryx.continuation import continue_on_device
    from ..records import lock_run

    # Read again for every run: another run's rollback expired what it had changed.
    run, device = await db.get(WorkflowRun, run_id), await db.get(UserDevice, device_id)
    if run is None or device is None:
        return False
    waiting = dict(dict(run.node_state or {}).get("waiting") or {})
    if waiting.get("device_id") != device_id:
        return waiting.get("reason") == "device_offline" and await _replace_offline_runner(db, run, device)
    if waiting.get("refused"):
        return False  # a refused turn is not fixed by the device coming online: the person changes the runtime
    if waiting.get("reason") == REASON_MODEL_GATEWAY and _gateway_down():
        await _bounded_gateway_wait(db, run)
        return False
    if _not_yet(waiting.get("retry_after")):
        return False
    run = await lock_run(db, run)
    if run.status != STATUS_WAITING or run.waiting_kind != WAITING_DEVICE:
        return False
    if dict((run.node_state or {}).get("waiting") or {}) != waiting:
        return False
    leave_waiting(db, run, cause="device_available")
    await continue_on_device(db, run)
    return True


async def resume_for_device(db: AsyncSession, device_id: str) -> list[str]:
    from ....db.core import ensure_savepoint_transaction
    from ....models.security.device import DEFAULT_MAX_PARALLEL_JOBS, UserDevice
    from ...devices.hub import device_hub
    from ...devices.jobs import counted_job_count

    device = await db.get(UserDevice, device_id)
    if device is None or device.paused or not device_hub.reachable(device):
        return []
    if await counted_job_count(db, device_id) >= int(device.max_parallel_jobs or DEFAULT_MAX_PARALLEL_JOBS):
        return []
    run_ids = (await db.execute(select(WorkflowRun.id).where(
        WorkflowRun.status == STATUS_WAITING, WorkflowRun.waiting_kind == WAITING_DEVICE
    ).order_by(WorkflowRun.created_at, WorkflowRun.id))).scalars().all()
    if run_ids:
        await ensure_savepoint_transaction(db)
    resumed: list[str] = []
    for run_id in run_ids:
        try:
            async with db.begin_nested():  # the caller still commits; a failed run takes only its own changes back
                moved = await _resume_waiting_run(db, run_id, device_id)
        except Exception:  # noqa: BLE001 - one run that cannot resume never costs the others; the next check retries
            logger.warning("workflow_run.device_resume_failed run=%s device=%s", run_id, device_id, exc_info=True)
            continue
        if moved:
            resumed.append(run_id)
    return resumed


__all__ = ["REASON_FOLDER_BUSY", "REASON_MODEL_GATEWAY", "REASON_MODEL_RETRY", "REASON_PLATFORM_RETRY",
           "WAITABLE_REASONS", "leave_waiting", "resume_for_device", "wait_for_device", "wait_refused",
           "waiting_question"]
