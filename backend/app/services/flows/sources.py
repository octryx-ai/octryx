"""A Workspace's sources as its people see them: the platform's, its plugins', whether each is connected here and
with which settings; a Workspace admin connects or disconnects one."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project
from ..workflow_runs.sources.binding import bind_source, bindings, unbind_source
from ..workflow_runs.sources.contract import (
    SourceContractError,
    is_known_source,
    registered_source,
    source_is_external,
    source_keys,
)
from ..workflow_runs.sources.trigger import ALWAYS_BOUND


def _query_fields(key: str) -> list[str] | None:
    # What the editor may put into a Read block's query for this source; None: every query field.
    if not is_known_source(key):
        return None
    fields = registered_source(key).query_fields
    return sorted(fields) if fields is not None else None


async def sources_view(db: AsyncSession, project: Project) -> list[dict[str, Any]]:
    from ..workflow_runs.sources.plugin import workspace_plugin_sources

    bound = {**bindings(project), **{key: {} for key in ALWAYS_BOUND}}
    known = [(key, registered_source(key).title) for key in source_keys()]
    known += [(found.key, found.title) for found in await workspace_plugin_sources(db, project.id)]
    listed = {key for key, _title in known}
    # A connected source whose plugin is gone stays listed, so an admin can disconnect it.
    known += [(key, key) for key in sorted(bound) if key not in listed]
    # A built-in source is always connected: it reads only what started the run, never a Workspace's system.
    return [{"key": key, "title": title, "external": source_is_external(key), "bound": key in bound,
             "available": key in listed, "settings": bound.get(key), "built_in": key in ALWAYS_BOUND,
             "query_fields": _query_fields(key)}
            for key, title in known]


async def change_binding(db: AsyncSession, project: Project, body: dict[str, Any]) -> list[dict[str, Any]]:
    from ..project.service import get_project_config

    key, connect = str(body.get("source") or ""), body.get("bound")
    if key in ALWAYS_BOUND:
        raise HTTPException(status_code=422, detail={"code": "flow_source_built_in",
                                                     "message": f"'{key}' is built in: always connected."})
    if not isinstance(connect, bool):
        raise HTTPException(status_code=422, detail={"code": "flow_field_invalid",
                                                     "message": "bound is true or false."})
    try:
        if connect:
            await _require_installed(db, project, key)
            bind_source(project, key, body.get("settings"), await get_project_config(project.id, db))
        else:
            unbind_source(project, key)  # also a source that is no longer installed
    except SourceContractError as error:
        raise HTTPException(status_code=422, detail={"code": error.code, "message": str(error)}) from None
    return await sources_view(db, project)


async def _require_installed(db: AsyncSession, project: Project, key: str) -> None:
    from ..workflow_runs.sources.plugin import PREFIX, plugin_source

    if key.startswith(PREFIX) and await plugin_source(db, project.id, key) is None:
        raise SourceContractError("unknown_source", f"No plugin active in this Workspace offers the source '{key}'.")


def offered_sources(sources: list[dict[str, Any]], *, starts_on_change: bool) -> list[dict[str, Any]]:
    # A built-in source reads only what started a run: a flow that starts on no change is never offered it.
    return [source for source in sources if source["bound"] and source["available"]
            and (starts_on_change or not source["built_in"])]


def require_when_for_built_in(definition: dict[str, Any] | None, when: list[Any]) -> None:
    from ..workflow_runs.sources.binding import flow_sources

    if definition and not when and set(flow_sources(definition)) & ALWAYS_BOUND:
        raise HTTPException(status_code=422, detail={
            "code": "flow_trigger_needs_when",
            "message": "Only a flow that starts on a change reads the change that started it: give it a When first."})


def require_bound_sources(project: Project, definition: dict[str, Any]) -> None:
    from ..workflow_runs.sources.binding import unbound_sources

    if missing := unbound_sources(project, definition):
        raise HTTPException(status_code=422, detail={
            "code": "flow_source_unbound",
            "message": f"Not connected to this Workspace: {', '.join(missing)}. A Workspace admin connects it."})


__all__ = ["change_binding", "offered_sources", "require_bound_sources", "require_when_for_built_in",
           "sources_view"]
