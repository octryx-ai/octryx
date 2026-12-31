"""The platform's configured public origin and the chat links built on it. No origin configured means no link."""

from __future__ import annotations

from urllib.parse import urlsplit

from ..config import get_settings


def public_origin(raw: object = None) -> str | None:
    value = str(get_settings().platform_public_origin if raw is None else raw or "").strip()
    if not value:
        return None
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return None
    if parts.path not in {"", "/"} or parts.query or parts.fragment or parts.username or parts.password:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    host = parts.hostname if ":" not in parts.hostname else f"[{parts.hostname}]"
    return f"{parts.scheme}://{host}" + (f":{port}" if port else "")


def session_link(origin: str, session_id: str) -> str:
    return f"{origin}/chat?session_id={session_id}"


__all__ = ["public_origin", "session_link"]
