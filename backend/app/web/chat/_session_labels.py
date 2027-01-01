"""Title, preview text and pin of a chat session as the thread list and the header show them."""

from ...models import Message
from ...models import Session as AgentSession

__all__ = [
    "session_is_pinned",
    "session_preview_from_content",
    "session_title",
    "session_title_from_content",
]


def session_is_pinned(session: AgentSession | None) -> bool:
    metadata = session.metadata_ if session and isinstance(session.metadata_, dict) else {}
    return bool(metadata.get("pinned"))


def session_title(session: AgentSession, first_user_message: Message | None, fallback: str = "New thread") -> str:
    metadata = session.metadata_ or {}
    if metadata.get("title"):
        return str(metadata["title"])
    if first_user_message and first_user_message.content:
        return first_user_message.content[:80]
    return fallback


def session_title_from_content(
    session: AgentSession,
    first_user_content: str | None,
    fallback: str = "New thread",
) -> str:
    metadata = session.metadata_ or {}
    if metadata.get("title"):
        return str(metadata["title"])
    return str(first_user_content or "").strip()[:80] or fallback


def session_preview_from_content(last_message_content: str | None, *, limit: int = 120) -> str:
    return str(last_message_content or "")[:limit]
