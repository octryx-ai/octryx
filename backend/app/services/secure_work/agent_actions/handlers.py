"""One handler per delivery action. Each resolves its Work Item inside the caller's grant scope before it acts."""

from __future__ import annotations

from functools import partial
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import User
from ...mcp_work_access import (
    WorkGrantScope,
    WorkToolHandler,
    require_listing_project,
    scoped_change_plan,
    scoped_work_item,
)
from ...workflow_run_contracts.work_item_runs import StartWorkItemRun
from ..access import require_work_operator
from ..coding.coding_execution import start_work_item_coding_agent_execution
from ..coding.coding_observability import get_work_item_coding_observability
from ..plans.change_plans import decide_change_plan, generate_change_plan
from ..plans.redeclare import redeclare_work_item
from ..plans.repository_planning import plan_work_item_change_units
from ..platform_item_context import build_work_item_context
from ..platform_item_sessions import link_validated_session_to_work_item, resolve_linkable_session
from ..platform_items import add_work_item_note, create_platform_work_item
from ..public_aliases import aliased
from ..serializers import serialize_work_item
from ..work_item_details import applied_preview, source_sync_preview
from ..workflow_mapping import transition_work_item
from .open_items import work_item_list
from .targets import (
    require_coding_start_targets,
    require_compatible_repository_profiles,
    require_payload_workflow_compatible,
    require_plan_workflow_compatible,
    transition_workflow_id,
)


async def work_item_find(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    item = await scoped_work_item(db, scope, arguments.get("work_item") or arguments.get("source_key"))
    serialized = serialize_work_item(item)
    return {
        key: serialized.get(key)
        for key in (
            "id",
            "source_key",
            "title",
            "work_state",
            "source_status",
            "source_url",
            "project_id",
            "assignee",
            "priority",
        )
    }


async def change_units_plan(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    await require_work_operator(db, user)
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    # The service replaces the active units before it reads profiles: check them first.
    await require_compatible_repository_profiles(db, item, arguments.get("units"))
    result = await plan_work_item_change_units(
        db,
        work_item_id=item.id,
        current_user=user,
        payload={"units": arguments.get("units") or []},
    )
    return {"work_item_id": item.id, "units": result.get("items", [])}


async def change_plan_generate(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    await require_work_operator(db, user)
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    payload = dict(arguments.get("payload") or {})
    await require_payload_workflow_compatible(db, item, payload.get("workflow_id"))
    plan = await generate_change_plan(
        db,
        work_item_id=item.id,
        current_user=user,
        payload=payload,
    )
    return {
        key: plan.get(key)
        for key in ("id", "version", "status", "acceptance_criteria", "validation_plan", "open_questions")
    }


async def change_plan_decide(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    await require_work_operator(db, user)
    plan = await scoped_change_plan(db, scope, arguments.get("change_plan_id"))
    await require_plan_workflow_compatible(db, plan)
    result = await decide_change_plan(
        db,
        change_plan_id=plan.id,
        current_user=user,
        payload={
            "action": arguments.get("action"),
            "reason": arguments.get("reason"),
            "human_verified_criteria": arguments.get("human_verified_criteria") or [],
        },
    )
    return {
        "plan_id": result["plan"]["id"],
        "status": result["plan"]["status"],
        "decision": result["decision"]["action"],
    }


async def work_item_redeclare(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    await require_work_operator(db, user)
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    return await redeclare_work_item(
        db,
        work_item_id=item.id,
        current_user=user,
        payload={"reason": arguments.get("reason"), "evidence": arguments.get("evidence") or {}},
    )


async def coding_agent_start(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any], start_run: StartWorkItemRun
) -> dict[str, Any]:
    await require_work_operator(db, user)
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    await require_coding_start_targets(db, item, arguments.get("change_unit_ids") or [])
    result = await start_work_item_coding_agent_execution(
        db,
        work_item_id=item.id,
        current_user=user,
        payload={
            "change_unit_ids": arguments.get("change_unit_ids") or [],
            "restart_from_scratch": bool(arguments.get("restart_from_scratch")),
        },
        start_run=start_run,
    )
    return {
        "status": result.get("status"),
        "reason": result.get("reason"),
        "session": result.get("session"),
        "blockers": result.get("blockers"),
        "lifecycle_transition": result.get("lifecycle_transition"),
    }


async def work_item_transition(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    await require_work_operator(db, user)
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    workflow_id = await transition_workflow_id(db, item, arguments.get("workflow_id"))
    result = await transition_work_item(
        db,
        workflow_id=workflow_id,
        work_item_id=item.id,
        current_user=user,
        payload={"to_state": arguments.get("to_state"), "reason": arguments.get("reason")},
        bind_preview=False,  # binding is for UI previews; this agent path is governed by its MCP work grant
    )
    applied = applied_preview(result["preview"])
    return {
        "work_state": result["work_state"],
        "source_sync": source_sync_preview(applied),
        **aliased("SYNC_ALIAS", applied),
    }


async def coding_observability(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    return await get_work_item_coding_observability(db, item.id)


async def work_item_create(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    requested_project = str(arguments.get("project_id") or "").strip()
    if requested_project:
        # The service re-checks membership; the grant binding narrows it before any write.
        require_listing_project(scope, requested_project)
    item = await create_platform_work_item(
        db,
        current_user=user,
        project_id=str(arguments.get("project_id") or ""),
        title=str(arguments.get("title") or ""),
        description=str(arguments.get("description") or ""),
        issue_type=str(arguments.get("issue_type") or "task"),
        epic_key=str(arguments.get("epic_key") or ""),
        labels=arguments.get("labels") if isinstance(arguments.get("labels"), list) else [],
        priority=str(arguments.get("priority") or "normal"),
    )
    return {
        "id": item.id,
        "source_key": item.source_key,
        "issue_type": item.issue_type,
        "work_state": item.work_state,
        "epic_key": item.epic_key,
        "project_id": item.project_id,
    }


async def work_item_context(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    # The handover context carries the latest Change Plan: plan navigation read boundary.
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    return await build_work_item_context(
        db,
        item=item,
        include_session_digests=bool(arguments.get("include_session_digests", True)),
    )


async def work_item_link_session(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    session = await resolve_linkable_session(
        db, item=item, client_session_id=str(arguments.get("client_session_id") or ""), current_user=user
    )
    return await link_validated_session_to_work_item(db, item=item, session=session, current_user=user)


async def work_item_note(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    item = await scoped_work_item(db, scope, arguments.get("work_item"))
    return await add_work_item_note(db, item=item, note=str(arguments.get("note") or ""), current_user=user)


WORK_ACTION_HANDLERS = {
    "work_item_find": work_item_find,
    "work_item_list": work_item_list,
    "work_item_create": work_item_create,
    "work_item_context": work_item_context,
    "work_item_link_session": work_item_link_session,
    "work_item_note": work_item_note,
    "change_units_plan": change_units_plan,
    "change_plan_generate": change_plan_generate,
    "change_plan_decide": change_plan_decide,
    "work_item_redeclare": work_item_redeclare,
    "coding_agent_start": coding_agent_start,
    "work_item_transition": work_item_transition,
    "coding_observability": coding_observability,
}


def work_tool_handlers(start_run: StartWorkItemRun) -> dict[str, WorkToolHandler]:
    # The callable form of the table: the surface that serves the tools says how a coding run starts.
    start = partial(WORK_ACTION_HANDLERS["coding_agent_start"], start_run=start_run)
    return {**WORK_ACTION_HANDLERS, "coding_agent_start": start}


__all__ = ["WORK_ACTION_HANDLERS", "work_tool_handlers"]
