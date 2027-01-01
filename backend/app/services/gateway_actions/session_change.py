"""What the session behind an MCP call may do: its run's phase, the person's role, its permission mode and class. Read
from what the platform recorded, never from the call's arguments; listing, search and every call ask the same."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.capability_requirements import CAPABILITY_CLASSES, CAPABILITY_READ_ONLY
from app.tool_contracts.session_rights import SessionToolRights
from app.tool_contracts.visibility import string_list

from ...models import DeviceJob, Session, User, WorkflowRun


def _known_class(value: Any) -> str:
    return value if isinstance(value, str) and value in CAPABILITY_CLASSES else CAPABILITY_READ_ONLY


async def _phase_rights(db: AsyncSession, run: WorkflowRun, user: User, gateway: Session, *, followed: bool,
                        may_change: bool) -> SessionToolRights:
    from ..workflow_runs.access import run_access
    from ..workflow_runs.octryx.contract import run_contract
    from ..workflow_runs.octryx.contract_phase import phase_denied_tools

    phase = (await run_contract(db, run, principal=user, session=gateway)).get("phase")
    if not phase:
        return SessionToolRights()  # a gate, or an item without work: reads only
    tools = dict(phase.get("tools") or {})
    running = run.status == "running"
    denied = phase_denied_tools(phase, running=running)  # the deny patterns are resolved in it for every named tool
    patterns = tuple(string_list(tools.get("deny_patterns")))
    if not running:
        # A paused or waiting run only reads, not narrowed to the phase's tools; what the phase denies stays denied.
        return SessionToolRights(denied=denied, denied_patterns=patterns) if followed else SessionToolRights()
    named = frozenset(tools.get("allow") or [])
    allowed = named - denied
    # A named agent without a published revision, or a specification this person cannot see: the phase has no tools.
    locked = bool(phase.get("agent_refusal") or phase.get("source_status"))
    changes = (may_change and not locked and phase.get("agent") is not None and run.project_id == gateway.project_id
               and await run_access(db, run, user) == "write")
    return SessionToolRights(
        capability_class=_known_class(phase.get("capability_class")) if changes else CAPABILITY_READ_ONLY,
        # Only the session that follows the run itself is narrowed: one started for the run's chat still has to join it.
        phase_tools=allowed if followed and (named or locked) else None,
        named_changes=allowed,  # an empty allowlist names none
        denied=denied if followed else frozenset(),
        denied_patterns=patterns if followed else (),
    )


def _mode_may_change(gateway: Session, job: DeviceJob | None) -> bool:
    from ..agent_gateway.capability_session import recorded_permission_mode
    from ..devices.run_trace import GATEWAY_JOB_KEY
    from ..session_contracts.child_limits import READ_ONLY_MODE

    # The terminal's own mode, recorded by its latest tool check inside and outside a run.
    if recorded_permission_mode(gateway) in (None, READ_ONLY_MODE):
        return False
    if job is None:
        return not dict(gateway.metadata_ or {}).get(GATEWAY_JOB_KEY)  # stamped with a job not this person's here
    return job.turn_permission_mode != READ_ONLY_MODE


async def session_tool_rights(db: AsyncSession, gateway: Session | None, user: User, workspace: str, *,
                              names_session: bool) -> SessionToolRights:
    # Fails closed: a session the call names but nobody knows, or one no tool check has classed yet, only reads.
    from ..agent_gateway.capability_session import EFFECTIVE_CAPABILITY_METADATA
    from ..agent_gateway.role_modes import CEILING_READ_ONLY, session_ceiling
    from ..devices.device_turn_results import caller_device_job
    from ..workflow_run_contracts.session_runs import active_run_for_session

    if not workspace:
        return SessionToolRights()
    role_may_change = await session_ceiling(db, user_id=str(user.id), workspace_id=workspace) != CEILING_READ_ONLY
    if not names_session:
        return SessionToolRights(approved_writes_only=role_may_change)
    if gateway is None:
        return SessionToolRights()
    job = await caller_device_job(db, gateway, user, workspace)
    may_change = role_may_change and _mode_may_change(gateway, job)
    run = own_run = await active_run_for_session(db, gateway.id)
    if run is None and job is not None:
        run = await active_run_for_session(db, job.session_id)
    if run is not None:
        return await _phase_rights(db, run, user, gateway, followed=own_run is not None, may_change=may_change)
    # Outside a run: the class the session's latest tool check recorded (plan mode and a read-only Workspace read).
    recorded = dict(gateway.metadata_ or {}).get(EFFECTIVE_CAPABILITY_METADATA)
    recorded_class = recorded.get("class") if isinstance(recorded, dict) else None
    return SessionToolRights(_known_class(recorded_class) if may_change else CAPABILITY_READ_ONLY)


__all__ = ["SessionToolRights", "session_tool_rights"]
