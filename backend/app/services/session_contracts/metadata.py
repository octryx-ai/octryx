"""Reading and writing one key of a session's metadata; a write always replaces the mapping, so it is persisted."""

from __future__ import annotations

from typing import Any


def get_session_metadata(session: Any) -> dict[str, Any]:
    metadata = session.metadata_ or {}
    return dict(metadata) if isinstance(metadata, dict) else {}


def get_session_metadata_text(session: Any, key: str) -> str:
    return str(get_session_metadata(session).get(key) or "").strip()


def set_session_metadata_value(session: Any, key: str, value: Any) -> None:
    metadata = get_session_metadata(session)
    if value in (None, ""):
        metadata.pop(key, None)
    else:
        metadata[key] = value
    session.metadata_ = metadata


__all__ = ["get_session_metadata", "get_session_metadata_text", "set_session_metadata_value"]
