"""What ``board_post``, ``board_read`` and ``board_ack`` do for one agent identity, on MCP and in the chat."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentBoardMessage, WorkItem
from ..mcp_board_tool_names import ACK_TOOL, POST_TOOL, READ_TOOL
from ..mcp_work_access import WorkGrantScope, require_listing_project
from .envelope import CONTENT_IS_DATA, RECIPIENT_AGENT, envelopes
from .identity import AgentIdentity, identity_handler
from .messages import AUTHOR_AGENT, Author, acknowledge, post_message
from .reading import addressee_for, limit_from, read_page


async def _post_project(db: AsyncSession, identity: AgentIdentity, scope: WorkGrantScope, arguments: dict) -> str:
    candidates = []
    if str(arguments.get("project_id") or "").strip():
        candidates.append(str(arguments["project_id"]).strip())
    item_id = str(arguments.get("work_item_id") or "").strip()
    if item_id:
        item = await db.get(WorkItem, item_id)
        if item is None or item.project_id not in scope.listing_project_ids:
            raise HTTPException(status_code=404, detail="Work item not found")
        candidates.append(item.project_id)
    reply_to = str(arguments.get("reply_to") or "").strip()
    if reply_to:
        parent = await db.get(AgentBoardMessage, reply_to)
        if parent is None or parent.project_id not in scope.listing_project_ids:
            raise HTTPException(status_code=404, detail="Message not found")
        candidates.append(parent.project_id)
    if not candidates and identity.project_id:
        candidates.append(identity.project_id)
    if not candidates:
        raise HTTPException(status_code=422, detail="project_id, work_item_id or reply_to is required")
    if len(set(candidates)) > 1:
        raise HTTPException(status_code=422, detail="project_id, work_item_id and reply_to name different Workspaces")
    require_listing_project(scope, candidates[0])
    return candidates[0]


def _readable_projects(scope: WorkGrantScope, project_id: Any) -> list[str]:
    text = str(project_id or "").strip()
    if text:
        require_listing_project(scope, text)
        return [text]
    return sorted(scope.listing_project_ids)


async def _post(db, identity, scope, arguments) -> dict[str, Any]:
    project_id = await _post_project(db, identity, scope, arguments)
    author = Author(AUTHOR_AGENT, identity.user_id, identity.ref_hash)
    message = await post_message(db, project_id=project_id, author=author, arguments=arguments)
    [envelope] = await envelopes(db, [message], viewer_kind=RECIPIENT_AGENT, viewer_ref=identity.ref_hash,
                                 include_acks=False)
    return {"message": envelope, "content_is_data": CONTENT_IS_DATA}


async def _read(db, identity, scope, arguments) -> dict[str, Any]:
    kind = str(arguments.get("kind") or "").strip() or None
    project_ids = _readable_projects(scope, arguments.get("project_id"))
    addressee = (
        await addressee_for(db, agent_hash=identity.ref_hash, user_id=identity.user_id, project_ids=project_ids)
        if arguments.get("addressed_to_me")
        else None
    )
    rows, next_cursor = await read_page(
        db,
        project_ids=project_ids,
        cursor=str(arguments.get("cursor") or "").strip() or None,
        work_item_id=str(arguments.get("work_item_id") or "").strip() or None,
        kind=kind,
        addressed_to=addressee,
        limit=limit_from(arguments.get("limit")),
    )
    items = await envelopes(db, rows, viewer_kind=RECIPIENT_AGENT, viewer_ref=identity.ref_hash, include_acks=False)
    return {"items": items, "next_cursor": next_cursor, "content_is_data": CONTENT_IS_DATA}


async def _ack(db, identity, scope, arguments) -> dict[str, Any]:
    count = await acknowledge(
        db, message_ids=arguments.get("message_ids"), project_ids=sorted(scope.listing_project_ids),
        kind=RECIPIENT_AGENT, ref=identity.ref_hash, user_id=identity.user_id,
    )
    return {"acked": count, "content_is_data": CONTENT_IS_DATA}


def board_tool_handlers(
    headers: Mapping[str, str] | None = None, *, identity: AgentIdentity | None = None
) -> dict[str, Any]:
    return {name: identity_handler(run, headers=headers, identity=identity)
            for name, run in ((POST_TOOL, _post), (READ_TOOL, _read), (ACK_TOOL, _ack))}


__all__ = ["board_tool_handlers"]
