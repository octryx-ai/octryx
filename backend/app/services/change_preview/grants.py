"""The central gate's per-call marks and consuming a session's approval grants."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ..tool_call_approval_ref import (
    approval_ref_for,
    build_change_request_fingerprint,
    enforced_approval_mark,
    record_approval_ref,
)


def record_enforced_approval_mark(context: Any, tool_name: str, payload: Any) -> None:
    marks = getattr(context, "enforced_approval_fingerprints", None)
    if isinstance(marks, set):
        marks.add(enforced_approval_mark(tool_name, payload))


def consume_enforced_approval_mark(context: Any, tool_name: str, payload: Any) -> bool:
    """Consume the central gate's mark for exactly this call, once (server-owned; nothing model-supplied)."""
    marks = getattr(context, "enforced_approval_fingerprints", None)
    mark = enforced_approval_mark(tool_name, payload)
    if not isinstance(marks, set) or mark not in marks:
        return False
    marks.discard(mark)
    return True


async def consume_change_preview_grant(
    db: AsyncSession | None,
    *,
    session_id: str | None,
    tool_name: str,
    payload: Any,
    context: Any = None,
    mark_payload: Any = None,
    consumed: dict[str, Any] | None = None,
) -> bool:
    """Consume one matching approval grant of the session; ``True`` when one was consumed."""
    if consume_enforced_approval_mark(context, tool_name, payload if mark_payload is None else mark_payload):
        return True
    if db is None or not session_id:
        return False
    session = await db.get(Session, session_id)
    if session is None:
        return False
    metadata = dict(session.metadata_ or {})
    grants = list(metadata.get("approval_grants") or [])
    fingerprint = build_change_request_fingerprint(tool_name, payload)
    remaining: list[dict[str, Any]] = []
    matched = False
    for grant in grants:
        if (
            not matched
            and str(grant.get("tool_name") or "").strip() == tool_name
            and str(grant.get("request_fingerprint") or "").strip() == fingerprint
        ):
            matched = True
            if consumed is not None:
                consumed["approval_id"] = grant.get("approval_id")
            continue
        remaining.append(grant)
    if matched:
        metadata["approval_grants"] = remaining
        session.metadata_ = metadata
        await db.flush()
    return matched


__all__ = [
    "approval_ref_for",
    "build_change_request_fingerprint",
    "consume_change_preview_grant",
    "consume_enforced_approval_mark",
    "enforced_approval_mark",
    "record_approval_ref",
    "record_enforced_approval_mark",
]
