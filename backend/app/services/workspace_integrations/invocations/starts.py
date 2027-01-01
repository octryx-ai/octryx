"""Starting an invocation's target on the platform's own paths: a workflow run, an Action run or an agent turn."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AgentDefinition, Session, Task, User
from ....models.integration import Invocation
from ...action_run_contracts.start import TaskNotRunnableError
from ...agent_visibility import visible_agent_clause, workspace_agent_clause
from ...data_access import Viewer, run_as
from ...session_contracts.turn_end import CompletedTurnHandler
from ...workflow_run_contracts.invocation_input import INVOCATION_INPUT_KEY
from .inputs import checked_against
from .run_input import TRIGGER_INVOCATION
from .states import DENIED, NEEDS_APPROVAL, NEEDS_CLARIFICATION, NEEDS_CONFIGURATION, QUEUED, RUNNING

AGENT_PROMPT_FIELD = "prompt"


@dataclass
class Started:
    status: str
    reason: dict[str, Any] | None = None
    links: dict[str, Any] = field(default_factory=dict)


def _refused(state: str, code: str, message: str) -> Started:
    return Started(state, {"code": code, "message": message})


async def start_workflow(db: AsyncSession, user: User, invocation: Invocation) -> Started:
    from app.services.workflow_run_contracts.published_flows import published_phased_flow

    from ...workflow_runs.access import require_start_scope
    from ...workflow_runs.records import WorkflowRunError, new_chat_session, start_run

    published = await published_phased_flow(db, invocation.target_key, invocation.project_id)
    if published is None:
        return _refused(NEEDS_CONFIGURATION, "unknown_workflow", "The Workspace offers no such workflow.")
    _flow, version = published
    value = checked_against(dict(version.definition_json or {}).get("inputs"), dict(invocation.input or {}))
    try:
        await require_start_scope(db, user, project_id=invocation.project_id, item=None)
        session = await new_chat_session(db, user, invocation.project_id)
        run = await start_run(db, user=user, workflow_key=invocation.target_key, project_id=invocation.project_id,
                              work_item_id=None, repository=None, branch=None, session=session,
                              runtime_target=None, context={INVOCATION_INPUT_KEY: value})
    except WorkflowRunError as error:
        state = NEEDS_CONFIGURATION if error.state == NEEDS_CONFIGURATION else DENIED
        return _refused(state, error.code, str(error))
    return Started(RUNNING, links={"workflow_run_id": run.id, "session_id": session.id})


async def _takes_no_input(db: AsyncSession, task: Task) -> bool:
    from ....models.project.task import TaskStep
    from ...secure_work.intake.registry import sync_task_types

    # Only an Action's agent turn reads the input; its steps and an intake would drop it unseen.
    steps = await db.execute(select(TaskStep.id).where(TaskStep.task_id == task.id, TaskStep.is_enabled.is_(True))
                             .limit(1))
    return steps.scalar_one_or_none() is not None or task.task_type in sync_task_types()


async def _may_invoke(db: AsyncSession, user: User, task: Task) -> bool:
    from fastapi import HTTPException

    from ...access_control import assert_user_owns_resource
    from ..action_grants import action_grants, integration_of_principal

    # Its owner always may (an integration owns what it made with its key); any other integration needs a grant on
    # the Action, any other person is held to the "Run now" rule (a platform admin).
    if task.owner_id == user.id:
        return True
    integration = await integration_of_principal(db, user.id)
    if integration is not None:
        return integration.project_id == task.project_id and integration.id in action_grants(task)
    try:
        await assert_user_owns_resource(task.owner_id, user.id, db)
    except HTTPException:
        return False
    return True


async def start_action(db: AsyncSession, user: User, invocation: Invocation) -> Started:
    from ....runtime_lifecycle import get_task_scheduler

    task = await db.get(Task, invocation.target_key)
    if task is None or task.project_id != invocation.project_id or not await _may_invoke(db, user, task):
        # Another person's Action, or one not granted to this integration, answers like an unknown one.
        return _refused(NEEDS_CONFIGURATION, "unknown_action", "The Workspace has no such Action.")
    if await _takes_no_input(db, task):
        # Its steps and an intake run as the Action's owner and never read the input: only the owner starts them,
        # and without input.
        if task.owner_id != user.id:
            return _refused(NEEDS_CONFIGURATION, "action_runs_as_its_owner",
                            "This Action runs its own steps or reads a Work source as its owner; only its owner "
                            "invokes it.")
        if invocation.input:
            return _refused(NEEDS_CONFIGURATION, "action_takes_no_input",
                            "This Action runs its own steps or reads a Work source; it takes no input.")
    scheduler = get_task_scheduler()
    try:
        payload = await scheduler.run_task_now(task.id, trigger_type=TRIGGER_INVOCATION, started_by=user.id,
                                               run_input={INVOCATION_INPUT_KEY: dict(invocation.input or {})})
    except TaskNotRunnableError as error:
        return _refused(NEEDS_CONFIGURATION, str(error.reason), str(error))
    if payload.get("status") != "queued":
        return _refused(DENIED, "action_not_started", str(payload.get("reason") or payload.get("status")))
    task_run_id = str(payload["task_run_id"])
    if claim := await scheduler.claim_queued_run(task_run_id):
        # Like "Run now": this process runs it; a lost claim means a dispatcher already has it.
        run = scheduler._execute_task(task.id, trigger_type=TRIGGER_INVOCATION, task_run_id=task_run_id, claim=claim)
        asyncio.create_task(run_as(Viewer(user.id, workspace_id=invocation.project_id), run))
    return Started(QUEUED, links={"task_run_id": task_run_id})


async def _visible_agent(db: AsyncSession, user: User, invocation: Invocation) -> AgentDefinition | None:
    return (await db.execute(select(AgentDefinition).where(
        AgentDefinition.id == invocation.target_key, await visible_agent_clause(db, user.id),
        workspace_agent_clause(invocation.project_id)))).scalar_one_or_none()


def _turn_key(invocation: Invocation) -> str:
    # One turn per invocation: a repeated start of the same invocation finds its turn instead of making another.
    return f"invocation:{invocation.id}"


async def start_agent(db: AsyncSession, user: User, invocation: Invocation, *,
                      on_turn_completed: CompletedTurnHandler) -> Started:
    from ...secure_work.coding.coding_pipeline_session_sync import fail_pipeline_runs_for_session
    from ...session.turn_start import start_turn
    from ...session_contracts.turn_refusals import TurnRefusal
    from ...session_contracts.turn_request import SESSION_SCOPE_EXISTING, SESSION_SCOPE_OWN_OR_NEW, TurnRequest

    value = dict(invocation.input or {})
    prompt = value.get(AGENT_PROMPT_FIELD)
    if not isinstance(prompt, str) or not prompt.strip():
        return _refused(DENIED, "input_missing", "An agent invocation needs the input prompt.")
    if await _visible_agent(db, user, invocation) is None:
        return _refused(NEEDS_CONFIGURATION, "unknown_agent", "The Workspace offers no such agent.")
    # The turn prepares in sessions of its own: what this request wrote must be visible to them.
    await db.commit()
    # A thread the caller continues is a session of its own in this Workspace (checked by the caller).
    thread = invocation.session_id or ""
    prepared = await start_turn(TurnRequest(
        user_id=user.id, prompt=prompt.strip(), project_id=invocation.project_id, project_id_explicit=True,
        agent_id=invocation.target_key, idempotency_key=_turn_key(invocation), session_id=thread,
        session_scope=SESSION_SCOPE_EXISTING if thread else SESSION_SCOPE_OWN_OR_NEW),
        on_turn_unfinished=fail_pipeline_runs_for_session, on_turn_completed=on_turn_completed)
    if isinstance(prepared, TurnRefusal):
        detail = prepared.detail if isinstance(prepared.detail, dict) else {"message": str(prepared.detail)}
        return _refused(DENIED, str(getattr(prepared.state, "value", prepared.state)),
                        str(detail.get("message") or detail.get("code") or "The turn was refused."))
    if prepared.device_job_id is None:
        return await _held(db, prepared.session_id)
    return Started(QUEUED, links={"session_id": prepared.session_id, "device_job_id": prepared.device_job_id})


# A turn the execution gate held starts nothing a caller could follow: its decision is the invocation's state.
_HELD_STATES = {"needs_approval": NEEDS_APPROVAL, "needs_confirmation": NEEDS_APPROVAL,
                "needs_configuration": NEEDS_CONFIGURATION, "needs_clarification": NEEDS_CLARIFICATION}


async def _held(db: AsyncSession, session_id: str) -> Started:
    from ...session.execution_gate import evaluate_execution_gate

    session = await db.get(Session, session_id)
    await db.refresh(session)
    gate = evaluate_execution_gate(dict(session.metadata_ or {}).get("execution_profile"))
    held = _refused(_HELD_STATES.get(gate.status, DENIED), f"turn_{gate.status}", gate.reason)
    held.links["session_id"] = session_id
    return held


STARTERS = {"workflow": start_workflow, "action": start_action, "agent": start_agent}

__all__ = ["STARTERS", "Started"]
