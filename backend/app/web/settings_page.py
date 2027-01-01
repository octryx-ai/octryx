"""What the ``/admin/settings`` page shows: the signed-in person's own archived threads."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Message, Project, User
from ..models import Session as AgentSession

__all__ = ["build_settings_context"]


async def _archived_thread(db: AsyncSession, session: AgentSession, *, automatic_runtime_label: str) -> dict[str, Any]:
    query = select(Message).where(Message.session_id == session.id).order_by(Message.created_at.asc())
    messages = (await db.execute(query)).scalars().all()
    first_prompt = next((message.content for message in messages if message.role == "user" and message.content), "")
    project = await db.get(Project, session.project_id) if session.project_id else None
    metadata = session.metadata_ or {}
    return {
        "id": session.id,
        "title": metadata.get("title") or first_prompt[:72] or "Archived thread",
        "preview": (messages[-1].content or "")[:140] if messages else "",
        "message_count": len(messages),
        "project_name": project.name if project else "No project",
        "runtime_label": metadata.get("runtime_label") or automatic_runtime_label,
        "started_at": session.started_at,
    }


async def build_settings_context(request: Request, db: AsyncSession, *, user: User) -> dict[str, Any]:
    from ..services.runtime_options import list_chat_runtime_options

    label_by_id = {option["value"]: option["label"] for option in await list_chat_runtime_options(db)}
    automatic_runtime_label = label_by_id.get("", "Automatic fallback chain")
    sessions = (
        await db.execute(
            select(AgentSession)
            .where(AgentSession.user_id == user.id, AgentSession.status == "archived")
            .order_by(AgentSession.started_at.desc())
            .limit(100)
        )
    ).scalars().all()
    return {
        "request": request,
        "user": user,
        "archived_threads": [
            await _archived_thread(db, session, automatic_runtime_label=automatic_runtime_label)
            for session in sessions
        ],
    }
