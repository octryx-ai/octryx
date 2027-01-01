"""A flow's When: the changes that start it (type, optional source, a filter, an optional quiet window), kept beside its
schedule on the flow; who may change the flow sets it, and only types the Workspace can bind are taken."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FlowDefinition, FlowDefinitionVersion, Task, User
from .trigger_catalog import EventType, bindable_types

MAX_WHEN = 5
MAX_QUIET_MINUTES = 1440


def _refused(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": code, "message": message})


def _filter(raw: Any, fields: tuple[str, ...]) -> dict[str, str]:
    raw = raw if isinstance(raw, dict) else {}
    return {name: str(raw[name]).strip()[:200] for name in fields if str(raw.get(name) or "").strip()}


def normalized(raw: Any, event_type: EventType) -> dict[str, Any]:
    # The checks that need no Workspace: set_when and the flow generator's proposal both go through them.
    raw = raw if isinstance(raw, dict) else {}
    type_ = event_type.type
    source = str(raw.get("source") or "").strip()
    if source and event_type.sources and source not in event_type.sources:
        raise _refused("flow_when_source_unknown", f"'{type_}' does not come from '{source}'.")
    try:
        quiet = int(raw.get("quiet_minutes") or 0)
    except (TypeError, ValueError):
        quiet = -1
    if not 0 <= quiet <= MAX_QUIET_MINUTES:
        raise _refused("flow_when_quiet_invalid", f"The quiet window is 0 to {MAX_QUIET_MINUTES} minutes.")
    named = {name for name, value in dict(raw.get("filter") or {}).items() if str(value or "").strip()} \
        if isinstance(raw.get("filter"), dict) else set()
    unknown = sorted(named - set(event_type.filterable))
    if unknown:
        raise _refused("flow_when_filter_unknown", f"'{type_}' cannot be filtered by {', '.join(unknown)}.")
    from ..workflow_runs.sources.contract import source_is_external

    # A type that can carry outside content is external unless the binding names an internal source.
    external = event_type.external and not (source and not source_is_external(source))
    return {"type": type_, "source": source or None, "filter": _filter(raw.get("filter"), event_type.filterable),
            "quiet_minutes": quiet, "external": external}


def binding_of(types: list[EventType], raw: Any) -> dict[str, Any]:
    type_ = str(dict(raw).get("type") or "").strip() if isinstance(raw, dict) else ""
    event_type = next((item for item in types if item.type == type_), None)
    if event_type is None:
        raise _refused("flow_when_type_unknown", f"'{type_}' is not a change this Workspace can start a flow on.")
    return normalized(raw, event_type)


async def running_definition(db: AsyncSession, task: Task) -> dict[str, Any] | None:
    from .views import flow_key

    definition = (await db.execute(select(FlowDefinition).where(
        FlowDefinition.key == flow_key(task), FlowDefinition.project_id == task.project_id))).scalar_one_or_none()
    version = await db.get(FlowDefinitionVersion, definition.current_version_id) \
        if definition is not None and definition.current_version_id else None
    return dict(version.definition_json or {}) if version is not None else None


def unseen_post_from_start(definition: dict[str, Any] | None) -> bool:
    # Content from outside starts the flow itself: no Post may be reached from Start without an approval of the brief.
    from ..workflow_runs.graph import parse_phased_definition
    from ..workflow_runs.sources.post_approval import unseen_posts

    if not definition:
        return False
    graph = parse_phased_definition(definition)
    start = graph.start()
    return bool(start is not None and unseen_posts(graph, [start.id]))


async def set_when(db: AsyncSession, *, user: User, flow_id: str, payload: Any) -> dict[str, Any]:
    from .store import steward
    from .views import read_flow

    task = await steward(db, user, flow_id)
    raw = payload.get("when") if isinstance(payload, dict) else None
    if not isinstance(raw, list) or len(raw) > MAX_WHEN:
        raise _refused("flow_when_invalid", f"A flow starts on at most {MAX_WHEN} kinds of change.")
    types = await bindable_types(db, task.project_id)
    bindings = [binding_of(types, item) for item in raw]
    if any(binding["external"] for binding in bindings) and unseen_post_from_start(
            await running_definition(db, task)):
        raise _refused("flow_post_needs_approval", "This change comes from outside the company and the flow posts "
                       "it: put an approval step that shows the brief between the Compose and the Post first.")
    from .sources import require_when_for_built_in

    require_when_for_built_in(await running_definition(db, task), bindings)
    flow = dict(dict(task.config or {}).get("flow") or {})
    task.config = {**dict(task.config), "flow": {**flow, "when": bindings}}
    await db.commit()
    return await read_flow(db, user=user, flow_id=task.id)


async def when_types(db: AsyncSession, *, user: User, workspace_id: str) -> list[dict[str, Any]]:
    from ..flow_access.authoring import workspace_role

    project, _role = await workspace_role(db, user, workspace_id)
    return [event_type.view() for event_type in await bindable_types(db, project.id)]


__all__ = ["MAX_WHEN", "binding_of", "normalized", "running_definition", "set_when", "unseen_post_from_start",
           "when_types"]
