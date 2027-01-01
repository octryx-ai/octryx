"""The authenticated device can show the full prompt of a matching ticket owned by its user."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, ToolCall
from .confirmation import TOOL_CALL_STATUS_CONFIRMATION_ASKED

WORKFLOW_DECIDE_HOOK_TOOL = "mcp__octryx-knowledge__workflow_decide"


async def device_decision_preview(db: AsyncSession, *, owner_user_id: str, tool: str, preview: str) -> str | None:
    import json

    # The device only sees the tool input; its approval shows the full ask text.
    if tool != WORKFLOW_DECIDE_HOOK_TOOL:
        return None
    try:
        shown = json.loads(preview)
    except ValueError:
        return None
    if not isinstance(shown, dict):
        return None
    row = (await db.execute(
        select(ToolCall).join(Session, Session.id == ToolCall.session_id).where(
            Session.user_id == owner_user_id, ToolCall.tool_name == WORKFLOW_DECIDE_HOOK_TOOL,
            ToolCall.status == TOOL_CALL_STATUS_CONFIRMATION_ASKED,
            ToolCall.parameters["run_id"].as_string() == str(shown.get("run_id") or ""),
            ToolCall.parameters["action"].as_string() == str(shown.get("action") or ""),
            ToolCall.parameters["payload_hash"].as_string() == str(shown.get("payload_hash") or ""),
        ).order_by(ToolCall.created_at.desc()).limit(1)
    )).scalar_one_or_none()
    message = dict(row.result or {}).get("message") if row is not None else None
    return message if isinstance(message, str) and message else None
