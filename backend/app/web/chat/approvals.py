"""A session's approvals as the chat shows them: in words, with who decided and the change each one covers."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Approval, User
from ...services.change_preview import list_change_previews_by_approval_id, serialize_change_preview
from ...services.change_preview.presentation import approval_texts
from ...services.standing_approvals.argument_class import standing_rule_view
from ...time_utils import utc_isoformat

__all__ = ["approver_names", "load_session_approvals", "serialize_approval", "serialize_workspace_changes"]


def _summarize_change_preview(preview: dict) -> str:
    payload = preview.get("preview")
    if isinstance(payload, dict):
        for key in ("summary", "command", "path"):
            if isinstance(payload.get(key), str) and payload[key]:
                return payload[key]
    tool_name = str(preview.get("toolName") or "").strip()
    return tool_name or str(preview.get("requestFingerprint") or "").strip()


async def approver_names(db: AsyncSession, approvals: list[Approval]) -> dict[str, str]:
    ids = {str(approval.approved_by) for approval in approvals if approval.approved_by}
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.display_name, User.username).where(User.id.in_(ids)))).all()
    return {str(row.id): str(row.display_name or row.username or "") for row in rows}


def serialize_approval(
    approval: Approval, *, change_preview: dict | None = None,
    approver_name_by_id: dict[str, str] | None = None,
) -> dict:
    # ``title``/``subtitle``/``details``: the approval in words, as the approval page and the phone show it
    # (``change_preview/presentation``); the preview keeps its machine fields.
    preview = change_preview.get("preview") if isinstance(change_preview, dict) else None
    return {
        **approval_texts(preview if isinstance(preview, dict) else None, approval.action or ""),
        "id": approval.id,
        "taskRunId": approval.task_run_id or "",
        "sessionId": approval.session_id or "",
        "requestedBy": approval.requested_by,
        "approvedBy": approval.approved_by or "",
        "approvedByName": (approver_name_by_id or {}).get(str(approval.approved_by or "")) or "",
        "action": approval.action or "",
        "status": approval.status or "",
        "reason": approval.reason or "",
        "decisionNote": approval.decision_note or "",
        "createdAt": utc_isoformat(approval.created_at),
        "resolvedAt": utc_isoformat(approval.resolved_at),
        "changePreview": change_preview,
        # The scope "Always for this Workspace" would grant; null when it is not offered.
        "standingRule": standing_rule_view(change_preview),
    }


# The caller has checked the session is the person's own (``thread_lookup.get_owned_chat_session``).
async def load_session_approvals(db: AsyncSession, session_id: str) -> list[dict]:
    query = select(Approval).where(Approval.session_id == session_id).order_by(Approval.created_at.desc())
    approvals = list((await db.execute(query)).scalars().all())
    preview_by_approval_id = await list_change_previews_by_approval_id(db, [approval.id for approval in approvals])
    names = await approver_names(db, approvals)
    return [
        serialize_approval(
            approval,
            change_preview=serialize_change_preview(preview_by_approval_id.get(approval.id)),
            approver_name_by_id=names,
        )
        for approval in approvals
    ]


def serialize_workspace_changes(approvals: list[dict]) -> list[dict]:
    changes: list[dict] = []
    for approval in approvals:
        change_preview = approval.get("changePreview")
        if not isinstance(change_preview, dict):
            continue
        changes.append(
            {
                "id": change_preview.get("id") or "",
                "approvalId": approval.get("id") or "",
                "toolName": change_preview.get("toolName") or "",
                "requestFingerprint": change_preview.get("requestFingerprint") or "",
                "summary": _summarize_change_preview(change_preview),
                "status": approval.get("status") or "",
                "createdAt": change_preview.get("createdAt") or approval.get("createdAt") or None,
                "preview": change_preview.get("preview") if isinstance(change_preview.get("preview"), dict) else {},
            }
        )
    return sorted(changes, key=lambda item: str(item.get("createdAt") or ""), reverse=True)
