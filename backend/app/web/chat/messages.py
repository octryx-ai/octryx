"""One page of a thread's messages as the chat shows it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, ToolCall, User
from ...models import Session as AgentSession
from ...time_utils import utc_isoformat
from ._message_page import MessagePageBundle, load_message_page_bundle
from ._tool_calls import serialize_tool_call

__all__ = [
    "CHAT_MESSAGE_PAGE_SIZE",
    "load_chat_message_page",
    "message_origin",
    "message_page_limit",
    "serialize_message_page",
]

CHAT_MESSAGE_PAGE_SIZE = 80
MAX_CHAT_MESSAGE_PAGE_SIZE = 200
WORKFLOW_CONTINUATION_KEY = "workflow_continuation:"
DEVICE_ANSWER_KEY = "device_job:"
# The turn the platform starts on the run's main thread for its own git work (teamwork/device_items.flush).
PLATFORM_GIT_KEY = "teamwork:git:"


def message_page_limit(limit: int | None) -> int:
    return max(1, min(int(limit or CHAT_MESSAGE_PAGE_SIZE), MAX_CHAT_MESSAGE_PAGE_SIZE))


async def load_chat_message_page(
    db: AsyncSession,
    *,
    session: AgentSession,
    user: User,
    workspace_root: Path | None,
    selected_runtime_label: str,
    limit: int = CHAT_MESSAGE_PAGE_SIZE,
    before_message_id: str | None = None,
) -> tuple[list[dict], bool]:
    page_bundle = await load_message_page_bundle(
        db,
        session=session,
        user=user,
        limit=message_page_limit(limit),
        before_message_id=before_message_id,
    )
    return serialize_message_page(
        page_bundle,
        session=session,
        workspace_root=workspace_root,
        selected_runtime_label=selected_runtime_label,
    )


def serialize_message_page(
    page_bundle: MessagePageBundle,
    *,
    session: AgentSession,
    workspace_root: Path | None,
    selected_runtime_label: str,
) -> tuple[list[dict], bool]:
    feedback_by_message_id = {feedback["message_id"]: feedback for feedback in page_bundle.feedbacks}
    tool_calls_by_message: dict[str, list[ToolCall]] = {}
    for tool_call in page_bundle.tool_calls:
        if tool_call.message_id:
            tool_calls_by_message.setdefault(tool_call.message_id, []).append(tool_call)
    trace_by_message_id = {
        str(message_id): {"id": str(trace_id), "provider": str(provider or ""), "model": str(model or "")}
        for message_id, trace_id, provider, model in page_bundle.turn_trace_rows
        if message_id
    }
    message_rows: list[dict[str, Any]] = []
    for message in page_bundle.messages:
        trace = trace_by_message_id.get(message.id)
        author = _author(message, session)
        message_rows.append(
            {
                "id": message.id,
                "role": message.role,
                "content": message.content or "",
                "model": message.model,
                "runtimeLabel": _message_runtime_label(message, trace, session, selected_runtime_label),
                "providerName": (trace or {}).get("provider", ""),
                "createdAt": utc_isoformat(message.created_at),
                "toolEvents": [
                    serialize_tool_call(event, workspace_root=workspace_root)
                    for event in tool_calls_by_message.get(message.id, [])
                ],
                "turnTrace": None,
                "turnTraceId": (trace or {}).get("id") or None,
                "feedback": _serialize_feedback(feedback_by_message_id.get(message.id)),
                "origin": message_origin(message),
                "authorId": author,
                "authorName": page_bundle.authors.get(author or "") or None,
            }
        )
    return message_rows, page_bundle.has_more


def _message_runtime_label(
    message: Message, trace: dict[str, str] | None, session: AgentSession, selected_runtime_label: str
) -> str:
    label = _provider_model_label((trace or {}).get("provider", ""), (trace or {}).get("model", "") or message.model)
    if message.role != "assistant":
        return label
    session_label = str((session.metadata_ or {}).get("runtime_label") or "").strip()
    if not label:
        return session_label or selected_runtime_label
    if trace is None and session_label and message.model and session_label.endswith(message.model):
        return session_label
    return label


def _provider_model_label(provider: str | None, model: str | None) -> str:
    provider_value = (provider or "").strip()
    provider_display = "Orchestrator" if provider_value.lower() == "orchestrator" else provider_value
    return " / ".join(part for part in (provider_display, (model or "").strip()) if part)


# A user message older than the recorded author (no author_user_id) is shown under the session's owner.
def _author(message: Message, session: AgentSession) -> str | None:
    return (message.author_user_id or session.user_id) if message.role == "user" else None


def message_origin(message: Message) -> str | None:
    key = getattr(message, "idempotency_key", None) or ""
    if message.role == "user" and key.startswith(WORKFLOW_CONTINUATION_KEY):
        return "workflow"
    if message.role == "user" and key.startswith(PLATFORM_GIT_KEY):
        return "platform"
    if message.role == "assistant" and key.startswith(DEVICE_ANSWER_KEY):
        return "device"
    return None


def _serialize_feedback(entry: dict | None) -> dict | None:
    if entry is None:
        return None
    return {
        "rating": entry["rating"],
        "liked": entry["liked"],
        "disliked": entry["disliked"],
        "aspects": entry["aspects"],
        "createdAt": utc_isoformat(entry["created_at"]),
        "updatedAt": utc_isoformat(entry["updated_at"]),
    }
