"""Change watches on bound sources: a source no Work item sync covers is read through the source contract on the
Workspace's interval as each author of a flow bound to it; a newer item reaches only that author's flows."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models import Project, SourceWatch, Task, User, WorkItemSyncConfig
from ...models.project.task import WORKFLOW_RUN_BINDING
from ...time_utils import utc_now
from .trigger_catalog import EventType, register_event_family
from .trigger_match import when_of
from .trigger_outbox import BULK_THRESHOLD, emit_event

logger = logging.getLogger(__name__)
SOURCE_NEW, SOURCE_CHANGED = "source.item_new", "source.item_changed"
DEFAULT_POLL_MINUTES, MIN_POLL_MINUTES, MAX_POLL_MINUTES = 15, 5, 1440
WATCH_LIMIT = 200
OCTRYX_SOURCE = "octryx"
SINCE_MARGIN = timedelta(minutes=2)  # a source reads since in whole minutes: the exact filter drops the overlap


def poll_minutes(project: Project | None) -> int:
    value = dict(dict(project.config or {}).get("flows") or {}).get("poll_minutes") if project is not None else None
    return value if isinstance(value, int) and MIN_POLL_MINUTES <= value <= MAX_POLL_MINUTES else DEFAULT_POLL_MINUTES


def checked_poll_minutes(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or not MIN_POLL_MINUTES <= raw <= MAX_POLL_MINUTES:
        raise HTTPException(status_code=422, detail={
            "code": "flow_poll_minutes_invalid",
            "message": f"Sources are read for changes every {MIN_POLL_MINUTES} to {MAX_POLL_MINUTES} minutes."})
    return raw


async def _synced_keys(db: AsyncSession, workspace_id: str) -> set[str]:
    # A system that syncs into Work items starts flows through its Work item events, never twice.
    types = (await db.execute(select(WorkItemSyncConfig.source_type).where(
        WorkItemSyncConfig.project_id == workspace_id, WorkItemSyncConfig.is_active.is_(True)))).scalars()
    from ..team_facts.store import SAME_ACCOUNTS

    keys = {str(kind) for kind in types}
    return keys | {alias for alias, owner in SAME_ACCOUNTS.items() if owner in keys}


async def watchable_sources(db: AsyncSession, workspace_id: str) -> list[str]:
    from ..workflow_runs.sources.binding import bindings
    from ..workflow_runs.sources.contract import is_known_source

    bound = {key for key in bindings(await db.get(Project, workspace_id)) if is_known_source(key)}
    return sorted(bound - await _synced_keys(db, workspace_id))


async def _source_types(db: AsyncSession, workspace_id: str) -> list[EventType]:
    keys = tuple(await watchable_sources(db, workspace_id))
    if not keys:
        return []
    return [EventType(SOURCE_NEW, "A new item in a source", "source_item", external=True, sources=keys),
            EventType(SOURCE_CHANGED, "An item in a source changes", "source_item", external=True, sources=keys)]


register_event_family("source.", _source_types)


def _moment(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)) if moment else None


async def _wanted(db: AsyncSession) -> set[tuple[str, str, str]]:
    # (Workspace, source, author): a source is read once per author whose flow's When names it, with that access.
    from ..flow_access.dispatch_guard import author_unavailable, is_flow

    wanted: set[tuple[str, str, str]] = set()
    watchable: dict[str, set[str]] = {}
    tasks = (await db.execute(select(Task).where(Task.dispatch_binding == WORKFLOW_RUN_BINDING,
                                                 Task.is_active.is_(True)))).scalars().all()
    for task in tasks:
        bindings = [item for item in when_of(task) if item.get("type") in (SOURCE_NEW, SOURCE_CHANGED)]
        # An author who left the Workspace or lost the right to make flows no longer reads its sources.
        if not bindings or not is_flow(task) or await author_unavailable(db, task) is not None:
            continue
        if task.project_id not in watchable:
            watchable[task.project_id] = set(await watchable_sources(db, task.project_id))
        allowed = watchable[task.project_id]  # a sync turned on, or a source unbound, after the When was saved
        for binding in bindings:
            keys = [binding["source"]] if binding.get("source") else allowed
            wanted |= {(task.project_id, key, task.owner_id) for key in keys if key in allowed}
    return wanted


async def _read(db: AsyncSession, workspace_id: str, key: str, owner_id: str,
                since: datetime | None) -> list[dict[str, Any]]:
    from ..project.service import get_project_config
    from ..workflow_runs.sources.binding import bound_settings
    from ..workflow_runs.sources.contract import SourceRequest, list_items, source_admits

    settings = await bound_settings(db, workspace_id, key)
    source_admits(key, await get_project_config(workspace_id, db), settings)
    query = {"limit": WATCH_LIMIT, **({"since": (since - SINCE_MARGIN).isoformat()} if since else {})}
    answer = await list_items(db, key, SourceRequest(workspace_id, query, None, settings,
                                                     requester=await db.get(User, owner_id)))
    return answer["items"]


def _dedupe(key: str, owner_id: str, item: dict[str, Any]) -> str:
    return f"source:{key}:{owner_id}:{item.get('id')}:{item.get('updated_at')}"


async def watch_source(db: AsyncSession, workspace_id: str, key: str, owner_id: str) -> int:
    from ..workflow_runs.sources.contract import SourceContractError, source_is_external

    watch = (await db.execute(select(SourceWatch).where(
        SourceWatch.project_id == workspace_id, SourceWatch.source_key == key,
        SourceWatch.owner_id == owner_id))).scalar_one_or_none()
    if watch is None:
        watch = SourceWatch(project_id=workspace_id, source_key=key, owner_id=owner_id, seen_ids=[])
        db.add(watch)
    due = watch.last_polled_at is None or watch.last_polled_at + timedelta(
        minutes=poll_minutes(await db.get(Project, workspace_id))) <= utc_now()
    if not due:
        return 0
    watch.last_polled_at = utc_now()
    try:
        items = await _read(db, workspace_id, key, owner_id, _moment(watch.high_water))
    except Exception as error:  # recorded, so a failing source waits its interval instead of being read every tick
        if not isinstance(error, SourceContractError):
            logger.exception("source watch read failed workspace=%s source=%s", workspace_id, key)
        watch.last_error = error.code if isinstance(error, SourceContractError) else type(error).__name__
        await db.commit()
        return 0
    watch.last_error = None
    dated = [(moment, item) for item in items if (moment := _moment(item.get("updated_at"))) is not None]
    newest = max((moment for moment, _item in dated), default=None)
    baseline, high = watch.high_water is None, _moment(watch.high_water)
    seen = set(watch.seen_ids or [])
    fresh = [] if baseline else [(moment, item) for moment, item in dated if moment > high or (
        moment == high and str(item.get("id")) not in seen)]
    for moment, item in fresh:
        created = _moment(item.get("created_at"))
        # Made after the last read, or in its last moment without being among what it saw: new, not changed.
        new = created is not None and (created > high or (created == high and str(item.get("id")) not in seen))
        type_ = SOURCE_NEW if new else SOURCE_CHANGED
        own_run = item.get("id") if key == OCTRYX_SOURCE and item.get("kind") == "run" else None
        await emit_event(db, workspace_id=workspace_id, type=type_, subject_kind="source_item", source=key,
                         subject_id=f"{key}:{item.get('id')}", data=item, audience=owner_id,
                         caused_by_run=own_run,  # an Octryx run is its own cause: its flow never restarts on it
                         dedupe_key=_dedupe(key, owner_id, item),
                         external=source_is_external(key) or bool(item.get("external")),
                         occurred_at=moment.astimezone(UTC).replace(tzinfo=None),
                         bulk=len(fresh) > BULK_THRESHOLD)  # a bulk edit in the source, not that many changes
    if newest is not None and (high is None or newest >= high):
        watch.high_water = newest.isoformat()
        watch.seen_ids = sorted({str(item.get("id")) for moment, item in dated if moment == newest})[:WATCH_LIMIT]
    elif baseline:
        watch.high_water = utc_now().replace(tzinfo=UTC).isoformat()  # an empty first read: changes from now on
    await db.commit()
    return len(fresh)


async def _forget_unwanted(db: AsyncSession, wanted: set[tuple[str, str, str]]) -> None:
    # A watch wanted again later starts from a fresh baseline, never from a stale mark that would flood its flows.
    for watch in (await db.execute(select(SourceWatch))).scalars().all():
        if (watch.project_id, watch.source_key, watch.owner_id) not in wanted:
            await db.execute(delete(SourceWatch).where(SourceWatch.id == watch.id))
    await db.commit()


async def watch_due_sources(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with session_factory() as db:
        wanted = await _wanted(db)
        await _forget_unwanted(db, wanted)
    emitted = 0
    for workspace_id, key, owner_id in sorted(wanted):
        try:
            async with session_factory() as db:
                emitted += await watch_source(db, workspace_id, key, owner_id)
        except Exception:  # one source failing never keeps the others from being read
            logger.exception("source watch failed workspace=%s source=%s", workspace_id, key)
    return emitted


__all__ = ["SOURCE_CHANGED", "SOURCE_NEW", "checked_poll_minutes", "poll_minutes", "watch_due_sources",
           "watch_source", "watchable_sources"]
