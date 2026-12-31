"""Read views of the channels: configured and available ones, their conversations and their Teams calls."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Message, Project, Session
from ...channel_config import ChannelConfigService
from ._admin_channel_common import channel_webhook_url, serialize_channel_config

__all__ = [
    "get_channel_details",
    "list_available_channels",
    "list_call_sessions",
    "list_channel_sessions",
    "list_configured_channels",
]


async def list_configured_channels(
    db: AsyncSession,
    *,
    request: Request,
    plugin_manager: Any,
) -> list[dict[str, Any]]:
    configs = await ChannelConfigService.get_all(db)
    return [serialize_channel_config(request, cfg, plugin_manager=plugin_manager) for cfg in configs]


async def list_available_channels(
    *,
    request: Request,
    plugin_manager: Any,
) -> list[dict[str, Any]]:
    result = []
    for plugin_id in plugin_manager.get_known_plugin_ids():
        info = plugin_manager.get_plugin_info(plugin_id)
        result.append(
            {
                "id": None,
                "plugin_id": plugin_id,
                "name": info.get("name", plugin_id),
                "description": info.get("description", ""),
                "project_id": None,
                "project_name": None,
                "enabled": False,
                "config": {},
                "status": "stopped",
                "updated_at": None,
                "config_fields": info.get("config_fields", []),
                "webhook_url": channel_webhook_url(request, None, plugin_id),
            }
        )
    return result


async def get_channel_details(
    db: AsyncSession,
    *,
    request: Request,
    channel_id: int,
    plugin_manager: Any,
) -> dict[str, Any]:
    cfg = await ChannelConfigService.get(db, channel_id)
    if cfg is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    info = plugin_manager.get_plugin_info(cfg.plugin_id)
    return {
        **serialize_channel_config(request, cfg, plugin_manager=plugin_manager),
        "description": info.get("description", ""),
        "config_fields": info.get("config_fields", []),
    }


def _serialize_channel_session(row: tuple[Session, str | None, int, Any]) -> dict[str, Any]:
    session, project_name, message_count, last_message_at = row
    meta = session.metadata_ or {}
    return {
        "id": session.id,
        "status": session.status,
        "project_id": session.project_id,
        "project_name": project_name,
        "agent_type": session.agent_type,
        "title": meta.get("title") or meta.get("channel_name") or "Channel thread",
        "channel": meta.get("channel"),
        "channel_id": meta.get("channel_id"),
        "channel_name": meta.get("channel_name"),
        "channel_key": meta.get("channel_key"),
        "conversation_id": meta.get("conversation_id"),
        "channel_type": meta.get("channel_type"),
        "sender_id": meta.get("sender_id"),
        "message_count": int(message_count or 0),
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "last_message_at": last_message_at.isoformat() if last_message_at else None,
    }


async def list_channel_sessions(db: AsyncSession, *, limit: int = 50) -> list[dict[str, Any]]:
    bounded_limit = max(1, min(int(limit or 50), 200))
    result = await db.execute(
        select(
            Session,
            Project.name.label("project_name"),
            func.count(Message.id).label("message_count"),
            func.max(Message.created_at).label("last_message_at"),
        )
        .outerjoin(Project, Project.id == Session.project_id)
        .outerjoin(Message, Message.session_id == Session.id)
        .where(Session.metadata_["channel_session"].as_boolean() == true())
        .group_by(Session.id, Project.name)
        .order_by(Session.started_at.desc())
        .limit(bounded_limit)
    )
    return [_serialize_channel_session(row) for row in result.all()]


async def list_call_sessions(db: AsyncSession, *, limit: int = 50) -> list[dict[str, Any]]:
    bounded_limit = max(1, min(int(limit or 50), 200))
    result = await db.execute(
        select(
            Session,
            Project.name.label("project_name"),
            func.count(Message.id).label("message_count"),
            func.max(Message.created_at).label("last_message_at"),
        )
        .outerjoin(Project, Project.id == Session.project_id)
        .outerjoin(Message, Message.session_id == Session.id)
        .where(Session.agent_type == "teams_call")
        .group_by(Session.id, Project.name)
        .order_by(Session.started_at.desc())
        .limit(bounded_limit)
    )
    rows = result.all()
    out = []
    for session, project_name, message_count, last_message_at in rows:
        meta = session.metadata_ or {}
        turns = int(message_count or 0) // 2  # each turn = 1 user + 1 assistant message
        out.append({
            "id": session.id,
            "call_id": meta.get("call_id", ""),
            "channel_id": meta.get("channel_id", ""),
            "project_id": session.project_id,
            "project_name": project_name or "",
            "status": session.status,
            "turns": turns,
            "message_count": int(message_count or 0),
            "last_error": meta.get("last_error"),
            "stt_provider": meta.get("stt_provider"),
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "ended_at": session.ended_at.isoformat() if session.ended_at else None,
            "last_activity_at": last_message_at.isoformat() if last_message_at else None,
        })
    return out
