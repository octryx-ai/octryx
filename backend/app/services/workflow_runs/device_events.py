"""Workflow side of a device channel. The caller keeps its transaction and owns delivery retries."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob
from .octryx.approval_loop import approval_requested
from .runtime_target.device_wait import resume_for_device
from .teamwork.scheduler import advance_due
from .teamwork.slots import slot_free, slot_free_sessions
from .wip import push_before_event, record_wip

LAUNCHER_STEP_ACTIONS = ("pipeline.run", "workspace.prepare")


async def launcher_step(db: AsyncSession, job: DeviceJob) -> bool:
    if job.turn_state != "sent" or not job.session_id:
        return False
    from app.services.workflow_run_contracts.session_runs import active_run_for_session

    from .graph import graph_for_run

    run = await active_run_for_session(db, job.session_id)
    if run is None or not run.current_node_id:
        return False
    node = (await graph_for_run(db, run)).nodes.get(run.current_node_id)
    return node is not None and str(dict(node.config or {}).get("action") or "") in LAUNCHER_STEP_ACTIONS


async def thread_offer(db: AsyncSession, job: DeviceJob) -> dict[str, Any]:
    from app.services.workflow_run_contracts.session_runs import active_run_for_session

    from ..session_contracts.child_shell import restricts_shell
    from .octryx.browser import phase_allows_browser
    from .octryx.context_pack import context_pack_request
    from .octryx.local_decisions import local_decisions_offer
    from .octryx.research import research_min_sources
    from .octryx.subagents import node_allows_subagents, turn_phase

    run = await active_run_for_session(db, job.session_id)
    phase = await turn_phase(db, run)
    research = bool(await research_min_sources(db, run, phase))
    defaults = await _tool_defaults(db, job.workspace_id)
    from .octryx.compaction import window
    from .octryx.turn_tools import builtin_tools, device_session_prompts, device_system_prompt

    tools = builtin_tools(run, phase)  # the phase's or its size class's built-in tools (data), else the default
    compact = window(run)  # Claude Code compacts there itself (``octryx.compaction``)
    return {"workflow_run_id": run.id if run is not None else None,
            **({"builtin_tools": tools} if tools else {}),
            **({"compact_window": compact} if compact else {}),
            "system_prompt": await device_system_prompt(db, run),
            **await device_session_prompts(db, run),
            "subagents": node_allows_subagents(phase), "browser": await phase_allows_browser(db, run, phase),
            # A restricted job's every call reaches the platform: its scope is decided there, never on the device.
            "local_decisions": None if await restricts_shell(db, job) else await local_decisions_offer(
                db, run, phase, job.owner_user_id),
            "web": defaults["web_tools"] == "all" or (defaults["web_tools"] == "research_only" and research),
            "browser_external": defaults["browser"] == "read_external",
            "context_pack": await context_pack_request(db, run, phase, job.session_id)}


async def _tool_defaults(db, workspace_id: str | None) -> dict[str, Any]:
    from ..agent_gateway.policy import load_workspace_policy
    from ..device_contracts.device_runs_keys import device_runs_section, tool_defaults

    loaded = await load_workspace_policy(db, workspace_id) if workspace_id else None
    raw = loaded.policy.raw if loaded is not None and loaded.policy is not None else {}
    return tool_defaults(device_runs_section(raw))


async def turn_ended(db: AsyncSession, job: DeviceJob, *, failure: str | None, said: str = "",
                     rejected: bool = False, seat_rate_limits: Any = None, stalled: bool = False) -> None:
    from .octryx.continuation import continue_after_device_turn
    from .teamwork.coordinator import main_turn_ended

    await continue_after_device_turn(db, job.session_id, failure=failure, said=said, rejected=rejected,
                                     seat_rate_limits=seat_rate_limits, ended=job)
    if not stalled:
        await main_turn_ended(db, job.session_id)


async def large_outputs(db: AsyncSession, session_id: str, tools: list[Any]) -> None:
    from . import run_memory

    await run_memory.large_outputs(db, session_id, tools)


__all__ = ["advance_due", "approval_requested", "large_outputs", "launcher_step", "push_before_event",
           "record_wip", "resume_for_device", "slot_free", "slot_free_sessions", "thread_offer", "turn_ended"]
