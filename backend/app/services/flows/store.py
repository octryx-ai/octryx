"""A flow = one published workflow + one scheduler Action bound to it, created, changed and removed together in one
transaction. The Action is never shown on its own to a flow author; history stays when a flow is removed."""

from __future__ import annotations

import math
import re
import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, FlowDefinition, Task, User
from ...models.project.task import WORKFLOW_RUN_BINDING
from ..flow_access.authoring import require_flow_admin, require_flow_author, workspace_role
from .blocks import compile_blocks
from .post_targets import definition_post_errors
from .sources import require_bound_sources, require_when_for_built_in
from .templates import DAILY_BRIEF, template_definition
from .views import flow_config, flow_key, list_flows, may_change, read_flow, visible_flow


def _schedule(raw: Any) -> str | None:
    if raw in (None, {}, ""):
        return None
    if not isinstance(raw, dict) or not str(raw.get("cron") or "").strip():
        raise HTTPException(status_code=422, detail={"code": "flow_schedule_invalid",
                                                     "message": "A schedule names a cron expression."})
    zone = str(raw.get("timezone") or "").strip()
    return f"TZ={zone} {str(raw['cron']).strip()}" if zone else str(raw["cron"]).strip()


def _budget(raw: Any) -> dict[str, Any]:
    cap = dict(raw or {}).get("max_cost_per_month_usd") if isinstance(raw, dict) else None
    if cap is None:
        return {}
    try:
        value = float(cap)
    except (TypeError, ValueError):
        value = -1.0
    if not math.isfinite(value) or value <= 0:
        raise HTTPException(status_code=422, detail={"code": "flow_budget_invalid",
                                                     "message": "A monthly cap is a positive amount in USD."})
    return {"max_cost_per_month_usd": value}


def _cap(raw: Any) -> int | None:
    if not isinstance(raw, bool) and raw in (None, "", 0):
        return None
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 < raw <= 10_000:
        raise HTTPException(status_code=422, detail={"code": "flow_cap_invalid",
                                                     "message": "Starts per hour is a whole number from 1 to 10000."})
    return raw


def _loop_threshold(raw: Any) -> int:
    from .trigger_subject import LOOP_STARTS, MAX_LOOP_STARTS

    if isinstance(raw, bool) or not isinstance(raw, int) or not LOOP_STARTS <= raw <= MAX_LOOP_STARTS:
        raise HTTPException(status_code=422, detail={"code": "flow_loop_threshold_invalid", "message": (
            f"Starts on one item per day is a whole number from {LOOP_STARTS} to {MAX_LOOP_STARTS}.")})
    return raw


async def _require_valid_schedule(expression: str | None) -> None:
    from ..task_schedule_authoring import require_task_schedule

    await require_task_schedule(expression)


def _key(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "flow"
    return f"flow-{slug}-{uuid.uuid4().hex[:8]}"


async def _named_workspace(db: AsyncSession, user: User, payload: dict[str, Any]) -> str:
    # Every Workspace the body names is checked (same 404) before the body is, so no field answers which ones exist.
    named = [str(payload.get(key) or "") for key in ("workspace_id", "project_id") if key in payload]
    for workspace_id in named or [""]:
        await workspace_role(db, user, workspace_id)
    if len(set(named)) > 1:
        raise HTTPException(status_code=422, detail={"code": "flow_workspace_ambiguous",
                                                     "message": "Name the flow's Workspace once."})
    return named[0] if named else ""


async def _require_dispatchable(db: AsyncSession, task: Task) -> None:
    # The scheduler's own rule for a workflow-bound Action, asked before the flow's Action is stored.
    from ...scheduler.dispatch.workflow_run_binding import WorkflowDispatchBindingError, require_workflow_bound_state

    try:
        await require_workflow_bound_state(db, task, has_steps=False)
    except WorkflowDispatchBindingError as refusal:
        raise HTTPException(status_code=422, detail={**refusal.as_metadata(), "field": "dispatch_binding"}) from None


async def create_flow(db: AsyncSession, *, user: User, payload: dict[str, Any]) -> dict[str, Any]:
    from ..flow_definitions.crud import create_flow_definition
    from ..flow_definitions.publishing import publish_flow_definition_version

    project = await require_flow_author(db, user, await _named_workspace(db, user, payload))
    name = str(payload.get("name") or "").strip()[:200]
    if not name:
        raise HTTPException(status_code=422, detail={"code": "flow_name_required", "message": "Name the flow."})
    budget = _budget(payload.get("budget"))
    if budget:
        await require_flow_admin(db, user, project.id)
    others_may_run = _flag(payload, "others_may_run") if "others_may_run" in payload else False
    if "blocks" in payload and ("template" in payload or "params" in payload):
        raise HTTPException(status_code=422, detail={"code": "flow_template_invalid",
                                                     "message": "Name a template with its params, or blocks."})
    if "blocks" in payload:  # made in the editor: the line of blocks as it is, no template
        template, definition = None, compile_blocks(payload["blocks"])
    else:
        template = str(payload.get("template") or DAILY_BRIEF)
        definition = template_definition(template, dict(payload.get("params") or {}))
    require_bound_sources(project, definition)
    require_when_for_built_in(definition, [])  # a new flow starts on no change yet
    if post_errors := await definition_post_errors(db, definition, project.id):
        raise HTTPException(status_code=422, detail={"code": post_errors[0]["code"],
                                                     "message": post_errors[0]["message"]})
    schedule = _schedule(payload.get("schedule"))
    await _require_valid_schedule(schedule)
    key = _key(name)
    created = await create_flow_definition(db, current_user=user, payload={
        "key": key, "name": name, "definition": definition, "project_id": project.id})
    # A read-only flow is published by its author; any other shape answers the four-eyes refusal (nothing is kept).
    await publish_flow_definition_version(db, version_id=created["versions"][0]["id"], current_user=user,
                                          self_publish=True)
    config = {"prompt": f"Run the flow '{name}'.",
              "flow": {"template": template, "budget": budget, "others_may_run": others_may_run},
              "workflow_run": {"workflow_key": key, "runtime_target": {"kind": "server"}}}
    task = Task(id=str(uuid.uuid4()), project_id=project.id, name=name, task_type="agent_run", schedule=schedule,
                config=config, is_active=True, owner_id=user.id, dispatch_binding=WORKFLOW_RUN_BINDING)
    await _require_dispatchable(db, task)
    db.add(task)
    await db.commit()
    return await read_flow(db, user=user, flow_id=task.id)


def _flag(payload: dict[str, Any], field: str) -> bool:
    value = payload.get(field)
    if not isinstance(value, bool):
        raise HTTPException(status_code=422, detail={"code": "flow_field_invalid",
                                                     "message": f"{field} is true or false."})
    return value


async def steward(db: AsyncSession, user: User, flow_id: str) -> Task:
    # Changing, pausing or removing a flow is for its author and the Workspace's admins; other members only view it.
    task, role = await visible_flow(db, user, flow_id)
    if not may_change(task, user, role):
        raise HTTPException(status_code=403, detail={
            "code": "flow_owner_required", "message": "Only the flow's author or a Workspace admin changes it."})
    return task


def _with_flow(task: Task, **changes: Any) -> None:
    flow = {**flow_config(task), **changes}
    task.config = {**dict(task.config), "flow": {key: value for key, value in flow.items() if value is not None}}


async def update_flow(db: AsyncSession, *, user: User, flow_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    task = await steward(db, user, flow_id)
    if "budget" in payload:
        await require_flow_admin(db, user, task.project_id)
        _with_flow(task, budget=_budget(payload["budget"]))
    if "max_starts_per_hour" in payload:
        # Nothing caps how often changes start a flow unless its Workspace admin sets a cap.
        await require_flow_admin(db, user, task.project_id)
        _with_flow(task, max_starts_per_hour=_cap(payload["max_starts_per_hour"]))
    if "others_may_run" in payload:
        _with_flow(task, others_may_run=_flag(payload, "others_may_run"))
    if "loop_threshold" in payload:
        # A flow that rightly starts often on one item (a ticket it follows) gets more starts before it pauses.
        _with_flow(task, loop_threshold=_loop_threshold(payload["loop_threshold"]))
        db.add(AuditLog(user_id=user.id, action="flow.loop_threshold", resource_type="flow", resource_id=task.id,
                        project_id=task.project_id, details={"loop_threshold": payload["loop_threshold"]}))
    if "schedule" in payload:
        task.schedule = _schedule(payload["schedule"])
        await _require_valid_schedule(task.schedule)
    if "name" in payload and str(payload["name"] or "").strip():
        task.name = str(payload["name"]).strip()[:200]
    if "active" in payload:
        task.is_active = _flag(payload, "active")
        if task.is_active:
            _with_flow(task, paused_reason=None)  # resumed: the dispatch check names a reason again if still true
    await db.commit()
    return await read_flow(db, user=user, flow_id=task.id)


async def remove_flow(db: AsyncSession, *, user: User, flow_id: str) -> None:
    task = await steward(db, user, flow_id)
    key = flow_key(task)
    definition = (await db.execute(select(FlowDefinition).where(
        FlowDefinition.key == key, FlowDefinition.project_id == task.project_id))).scalar_one_or_none() if key else None
    if definition is not None:
        definition.is_active = False  # its runs keep their history
    await db.delete(task)
    await db.commit()


async def run_flow(db: AsyncSession, *, user: User, flow_id: str) -> dict[str, Any]:
    from ..workflow_runs.records import WorkflowRunError, new_chat_session, start_run

    task, role = await visible_flow(db, user, flow_id)
    if not may_change(task, user, role) and flow_config(task).get("others_may_run") is not True:
        raise HTTPException(status_code=403, detail={
            "code": "flow_run_not_allowed", "message": "Only the flow's author or a Workspace admin starts it."})
    try:
        run = await start_run(db, user=user, workflow_key=flow_key(task), project_id=task.project_id,
                              session=await new_chat_session(db, user, task.project_id),
                              runtime_target={"kind": "server"})
    except WorkflowRunError as error:
        raise HTTPException(status_code=error.status_code, detail={"code": error.code, "message": str(error)}) from None
    await db.commit()
    return {"run_id": run.id, "status": run.status}


__all__ = ["create_flow", "list_flows", "read_flow", "remove_flow", "run_flow", "steward", "update_flow"]
