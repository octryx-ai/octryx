"""A Workspace's client sessions as one list. Only a Workspace admin sees a seat's allowance."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentPresence, User, WorkItem
from ...time_utils import utc_now
from ..access_control import require_project_scope, user_is_admin
from ..content_conversation.client import presence_sensitivity
from ..mcp_work_access import WorkGrantScope, require_listing_project
from ..work_claims.agent_session import session_key_hash
from .entries import PROFILE_SEAT, collapse_entries, device_names, displayed_state, entry_id, retained

LIST_LIMIT = 200
LIST_SCAN_LIMIT = 2000  # session rows read to build the entries (retention already bounds them to seven days)
LIST_TOOL = "agent_presence_list"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value is not None else None


async def _work_items(db: AsyncSession, project_id: str, keys: set[str]) -> dict[str, dict[str, str]]:
    if not keys:
        return {}
    rows = (
        await db.execute(
            select(WorkItem.id, WorkItem.source_key, WorkItem.title).where(
                WorkItem.project_id == project_id,
                or_(WorkItem.source_key.in_(sorted(keys)), WorkItem.id.in_(sorted(keys))),
            )
        )
    ).all()
    found: dict[str, dict[str, str]] = {}
    for item_id, key, title in rows:
        entry = {"id": item_id, "key": key, "title": title}
        found.setdefault(key, entry)
        found.setdefault(item_id, entry)
    return found


def _allowance(row: AgentPresence) -> dict[str, Any]:
    return {
        "five_hour_pct": row.five_hour_pct,
        "five_hour_resets_at": _iso(row.five_hour_resets_at),
        "seven_day_pct": row.seven_day_pct,
        "seven_day_resets_at": _iso(row.seven_day_resets_at),
        "status": row.allowance_status,
    }


async def list_presence(db: AsyncSession, *, project_id: str, include_allowance: bool) -> dict[str, Any]:
    now = utc_now()
    entries = collapse_entries(
        (
            await db.execute(
                select(AgentPresence, User.display_name, User.username)
                .join(User, User.id == AgentPresence.user_id)
                .where(AgentPresence.project_id == project_id, retained(now))
                .order_by(AgentPresence.last_seen_at.desc())
                .limit(LIST_SCAN_LIMIT)
            )
        ).all()
    )[:LIST_LIMIT]
    rows = [result for result, _ in entries]
    running = {entry_id(result[0]): count for result, count in entries}
    items_by_key = await _work_items(db, project_id, {row.work_item_key for row, _, _ in rows if row.work_item_key})
    # The current conversation's sensitive categories and counts (never content), for the badge.
    sensitive = await presence_sensitivity(db, [row.session_id for row, _, _ in rows])
    names = await device_names(db, (row.device_id for row, _, _ in rows))
    return {"items": [
        {
            "id": entry_id(row),
            "session_key_hash": session_key_hash(row.session_key),
            "sessions": running[entry_id(row)],
            "user": {"id": row.user_id, "display_name": display_name or username},
            "client": row.client,
            "device": {"id": row.device_id, "name": names.get(row.device_id)} if row.device_id else None,
            "profile": row.profile,
            "state": displayed_state(row, now),
            "work_item": items_by_key.get(row.work_item_key) if row.work_item_key else None,
            "branch": row.branch,
            "model": row.model,
            "last_seen_at": _iso(row.last_seen_at),
            "allowance": _allowance(row) if include_allowance and row.profile == PROFILE_SEAT else None,
            "sensitive": sensitive.get(row.session_id) if row.session_id else None,
        }
        for row, display_name, username in rows
    ]}


async def agent_presence_list(
    db: AsyncSession, *, user: User, scope: WorkGrantScope, arguments: dict[str, Any]
) -> dict[str, Any]:
    project_id = str(arguments.get("project_id") or "").strip()
    if not project_id:
        raise HTTPException(status_code=422, detail="project_id is required")
    # Same rule as REST: a platform admin reads every Workspace inside the grant's binding;
    # everyone else needs the Workspace in the grant's listing scope (membership narrowed by the binding).
    if not (await user_is_admin(db, user.id) and (scope.binding is None or project_id in scope.binding)):
        require_listing_project(scope, project_id)
    access = await require_project_scope(db, user.id, project_id)
    return await list_presence(db, project_id=project_id, include_allowance=access.project_admin)


AGENT_PRESENCE_TOOL_HANDLERS = {LIST_TOOL: agent_presence_list}

__all__ = ["AGENT_PRESENCE_TOOL_HANDLERS", "LIST_TOOL", "agent_presence_list", "list_presence"]
