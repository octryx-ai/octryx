"""What a transition apply leaves behind, applied or refused."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, User, WorkItem, WorkItemStateEvent, WorkItemWorkflowDefinition
from ...models.runtime.work_persistence_compat import PREVIEW_KEY, stored_preview
from .work_item_values import string_list

SOURCE_REFUSED = "transition_refused"
AUDIT_REFUSED = "secure_work.transition_refused"
MAX_DETAIL_CHARS = 1000


def record_write_back(item: WorkItem, result: dict[str, Any] | None) -> None:
    if not isinstance(result, dict) or not result.get("executed"):
        return
    status = result.get("resulting_status")
    if isinstance(status, str) and status.strip():
        item.source_status = status.strip()[:120]
    applied = string_list(result.get("labels_applied"))
    if applied:
        current = list(item.labels_json or [])
        item.labels_json = current + [label for label in applied if label not in current]


def create_state_event(
    *,
    item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    current_user: User,
    payload: dict[str, Any],
    preview: dict[str, Any],
    dry_run: bool,
) -> WorkItemStateEvent:
    return WorkItemStateEvent(
        work_item_id=item.id,
        workflow_id=workflow.id,
        from_state=item.work_state,
        to_state=preview["to_state"],
        actor_id=current_user.id,
        reason=str(payload.get("reason") or "").strip() or None,
        source=str(payload.get("source") or "manual").strip()[:80] or "manual",
        dry_run=dry_run,
        source_sync_preview_json=preview[PREVIEW_KEY],
        conflict_json=preview["conflict"],
    )


def transition_audit(
    current_user: User,
    item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    preview: dict[str, Any],
    *,
    action: str,
) -> AuditLog:
    return AuditLog(
        user_id=current_user.id,
        action=action,
        resource_type="work_item",
        resource_id=item.id,
        project_id=item.project_id,
        details={
            "source_key": item.source_key,
            "workflow_id": workflow.id,
            "workflow_name": workflow.name,
            "from_state": preview["from_state"],
            "to_state": preview["to_state"],
            "reason": preview["reason"],
            "conflict": preview["conflict"],
            PREVIEW_KEY: preview[PREVIEW_KEY],
        },
    )


def _detail(refusal: HTTPException) -> dict[str, Any]:
    detail = refusal.detail
    if isinstance(detail, dict):
        code = detail.get("code") or detail.get("reason")
        return {"code": str(code or "refused"), "message": str(detail.get("message") or "")[:MAX_DETAIL_CHARS]}
    return {"code": "refused", "message": str(detail or "")[:MAX_DETAIL_CHARS]}


async def record_refused_transition(
    db: AsyncSession,
    *,
    item: WorkItem,
    workflow: WorkItemWorkflowDefinition,
    current_user: User,
    to_state: str,
    reason: str | None,
    refusal: HTTPException,
) -> None:
    # Committed on its own, so the record survives the refused apply.
    detail = _detail(refusal)
    db.add(WorkItemStateEvent(
        work_item_id=item.id,
        workflow_id=workflow.id,
        from_state=item.work_state,
        to_state=to_state,
        actor_id=current_user.id,
        reason=reason or None,
        source=SOURCE_REFUSED,
        dry_run=False,
        source_sync_preview_json=stored_preview("refused", refusal=detail),
        conflict_json={},
    ))
    db.add(AuditLog(
        user_id=current_user.id,
        action=AUDIT_REFUSED,
        resource_type="work_item",
        resource_id=item.id,
        project_id=item.project_id,
        details={"source_key": item.source_key, "workflow_id": workflow.id, "from_state": item.work_state,
                 "to_state": to_state, "refusal_code": detail["code"]},
    ))
    # Its own commit: the request rolls back
    await db.commit()


__all__ = ["AUDIT_REFUSED", "SOURCE_REFUSED", "create_state_event", "record_refused_transition", "record_write_back",
           "transition_audit"]
