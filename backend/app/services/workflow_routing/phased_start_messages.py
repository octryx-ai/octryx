"""What the chat reads about a phased start: the issue, the run, a refusal and its retry hint."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.compatibility.work import ticket_field

from ...models import Message
from ...models import Session as AgentSession
from .phased_start import _text
from .ticket_start import UNCERTAIN, binding

_RETRY_HINT = "Press Start again to retry."


def refusal_text(error: Exception) -> str:
    detail = getattr(error, "detail", None)
    if isinstance(detail, dict):
        detail = detail.get("message") or detail.get("code")
    return _text(detail) or _text(error) or type(error).__name__


def _ticket_line(start: dict[str, Any], ticket: dict[str, Any] | None) -> str:
    if not ticket or not start.get(ticket_field(start)):
        return ""
    scope = start[ticket_field(start)]
    adapter = binding(start)
    label = adapter.LABEL if adapter else "Ticket"
    if ticket.get("key"):
        return f"Created {label} {scope['issue_type']} {ticket['key']} in {scope['project_key']}. "
    if ticket.get("state") == UNCERTAIN:
        return (f"{label} {scope['project_key']}: the {scope['issue_type']} may have been created, but {label} did not "
                f"confirm it ({ticket['error']}). Check the project before creating it by hand; it is not sent again. ")
    return (
        f"{label} {scope['project_key']}: the {scope['issue_type']} could not be created ({ticket['error']}); the Work "
        "item exists on the platform only. "
    )


def _retry_hint(error: str) -> str:
    error = error.strip()
    return error if error.endswith(_RETRY_HINT) else f"{error} {_RETRY_HINT}"


def started_message(start: dict[str, Any], started: dict[str, Any]) -> str:
    ticket = _ticket_line(start, started.get(ticket_field(start)))
    if "error" in started:
        error = str(started["error"]) if started.get("state") else _retry_hint(str(started["error"]))
        return f"{ticket}{start['workflow_title']} did not start: {error}"
    item = start["work_item"]
    return (f"{ticket}Started {start['workflow_title']} for {item['type_label']} {started['work_item_key']} "
            f"'{item['title']}'. Follow the run: [{start['workflow_title']} run]({started['href']})")


async def post_answer(db: AsyncSession, session: AgentSession, content: str | None,
                      completion_reason: str = "workflow_start_answered") -> None:
    from ..session_contracts.live_stream import session_stream_manager
    from ..session_contracts.paused_turns import end_chat_turn
    from ..session_contracts.run_pause import record_run_not_running
    from ..session_contracts.run_state import RUN_STATUS_COMPLETED

    if content:
        db.add(Message(id=str(uuid.uuid4()), session_id=session.id, role="assistant", content=content,
                       model="workflow-start"))
    metadata = dict(session.metadata_ or {})
    end_chat_turn(metadata)
    session.metadata_ = metadata
    record_run_not_running(session, RUN_STATUS_COMPLETED, completion_reason)
    await db.commit()
    if content:
        await session_stream_manager.publish(session.id, "agent_message",
                                             {"role": "assistant", "content": content, "model": "workflow-start"})


__all__ = ["post_answer", "refusal_text", "started_message"]
