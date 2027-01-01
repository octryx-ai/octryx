"""What the chat shows of the selected thread: its run, messages, approvals, stats and latest tool calls."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, TaskRun, ThreadContext, ToolCall, User
from ...models import Session as AgentSession
from ...services.session_workspace.workspace import resolve_session_workspace_root
from ._message_page import load_message_page_bundle
from ._selected_session_contract import SelectedRun
from ._thread_usage_stats import load_thread_usage_stats
from ._tool_calls import serialize_tool_call
from .approvals import load_session_approvals
from .messages import CHAT_MESSAGE_PAGE_SIZE, serialize_message_page
from .run_status import (
    effective_session_run_completion_reason,
    effective_session_run_status,
    session_status_for_chat,
    session_stop_reason,
)

__all__ = ["SelectedChatSessionState", "SelectedThreadRows", "load_selected_chat_session_state"]

_NO_RUN = SelectedRun(status="", run_status="", completion_reason="", stop_reason=None)
_LATEST_TOOL_CALLS = 20


@dataclass(slots=True, kw_only=True)
class SelectedThreadRows:
    selected_row: dict[str, Any] | None = None
    top_level_active_rows: list[dict[str, Any]] = field(default_factory=list)
    task_run_map: dict[str, TaskRun] = field(default_factory=dict)
    latest_task_run_by_session_id: dict[str, TaskRun] = field(default_factory=dict)


@dataclass(slots=True)
class SelectedChatSessionState:
    run: SelectedRun = _NO_RUN
    messages: list[dict[str, Any]] = field(default_factory=list)
    messages_has_more: bool = False
    right_panel_events: list[dict[str, Any]] = field(default_factory=list)
    thread_stats: dict[str, Any] | None = None
    thread_context: ThreadContext | None = None
    approvals: list[dict[str, Any]] = field(default_factory=list)


def _selected_run(session: AgentSession, threads: SelectedThreadRows, messages: list[Message]) -> SelectedRun:
    task_run = threads.latest_task_run_by_session_id.get(session.id) or threads.task_run_map.get(
        str((session.metadata_ or {}).get("task_run_id") or "").strip()
    )
    last_answer = next(
        (message.content for message in reversed(messages) if message.role == "assistant" and message.content), None
    )
    return SelectedRun(
        status=session_status_for_chat(session, task_run),
        run_status=effective_session_run_status(session, task_run=task_run, fallback_content=last_answer),
        completion_reason=effective_session_run_completion_reason(
            session, task_run=task_run, fallback_content=last_answer
        ),
        stop_reason=session_stop_reason(session),
        task_run_id=task_run.id if task_run else "",
        task_status=(task_run.status or "") if task_run else "",
        task_error=(task_run.error or "") if task_run else "",
    )


# The thread and the sub-threads below it that the sidebar rows know.
def _session_tree_ids(session_id: str, top_level_rows: list[dict[str, Any]]) -> list[str]:
    rows_by_id = {row["id"]: row for row in top_level_rows}
    rows_by_id.update({child["id"]: child for row in top_level_rows for child in row.get("sub_threads") or []})
    collected: list[str] = []
    pending = [session_id]
    while pending:
        current_id = pending.pop()
        if current_id in collected or current_id not in rows_by_id:
            continue
        collected.append(current_id)
        children = rows_by_id[current_id].get("sub_threads") or []
        pending.extend(str(child.get("id") or "").strip() for child in children)
    return collected or [session_id]


async def _latest_tool_events(
    db: AsyncSession, session: AgentSession, workspace_root: Path | None
) -> list[dict[str, Any]]:
    query = select(ToolCall).where(ToolCall.session_id == session.id)
    newest_first = (
        await db.execute(query.order_by(ToolCall.created_at.desc(), ToolCall.id.desc()).limit(_LATEST_TOOL_CALLS))
    ).scalars().all()
    return [serialize_tool_call(tool_call, workspace_root=workspace_root) for tool_call in reversed(newest_first)]


async def load_selected_chat_session_state(
    db: AsyncSession,
    *,
    user: User,
    session: AgentSession,
    selected_runtime_label: str,
    threads: SelectedThreadRows,
) -> SelectedChatSessionState:
    # Refresh metadata to pick up writes from concurrent background tasks (e.g. a
    # chat-turn background task (services/session/turn_runner) may have updated run_status just now).
    await db.refresh(session, attribute_names=["metadata_"])
    workspace_root = await resolve_session_workspace_root(db, session, create=False)
    page = await load_message_page_bundle(db, session=session, user=user, limit=CHAT_MESSAGE_PAGE_SIZE)
    messages, messages_has_more = serialize_message_page(
        page, session=session, workspace_root=workspace_root, selected_runtime_label=selected_runtime_label
    )
    thread_stats = await load_thread_usage_stats(
        db, session_ids=_session_tree_ids(session.id, threads.top_level_active_rows)
    )
    if not thread_stats["last_model"] and page.messages:
        thread_stats["last_model"] = page.messages[-1].model or ""
    context_query = select(ThreadContext).where(ThreadContext.session_id == session.id)
    return SelectedChatSessionState(
        run=_selected_run(session, threads, page.messages),
        messages=messages,
        messages_has_more=messages_has_more,
        right_panel_events=await _latest_tool_events(db, session, workspace_root),
        thread_stats=thread_stats,
        thread_context=(await db.execute(context_query)).scalar_one_or_none(),
        approvals=await load_session_approvals(db, session.id),
    )
