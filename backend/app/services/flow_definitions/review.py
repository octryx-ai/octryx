"""The author of a draft version asks for the review a second admin's publish needs."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, User
from ...time_utils import utc_now
from ..flow_version_state import FlowVersionStateError, load_flow_version, load_version_flow
from ..workflow_runs.version_four_eyes import REVIEW_AWAITING, REVIEW_KEY, needs_four_eyes
from .crud import get_flow_definition
from .validation import validate_flow_definition

REVIEW_NOT_NEEDED = "review_not_needed"
NOT_THE_AUTHOR = "review_by_author_only"
NOT_A_DRAFT = "review_not_a_draft"


async def request_review(db: AsyncSession, *, version_id: str, current_user: User) -> dict[str, Any]:
    try:
        version = await load_flow_version(db, version_id)
        flow = await load_version_flow(db, version)
    except FlowVersionStateError as error:
        raise error.to_http() from None
    if flow.status == "archived" or not flow.is_active or version.status != "draft":
        raise HTTPException(status_code=409, detail={
            "reason": NOT_A_DRAFT, "message": "Only a draft of an active workflow can be reviewed."})
    if not needs_four_eyes(version):
        raise HTTPException(status_code=409, detail={
            "reason": REVIEW_NOT_NEEDED, "message": "This version is published without a second admin."})
    if version.created_by != current_user.id:
        raise HTTPException(status_code=403, detail={
            "reason": NOT_THE_AUTHOR, "message": "The author of the version requests its review."})
    report = validate_flow_definition(dict(version.definition_json or {}))
    if not report["valid"]:
        version.validation_report = report
        await db.flush()
        raise HTTPException(status_code=422, detail=report)
    metadata = dict(version.publish_metadata or {})
    if dict(metadata.get(REVIEW_KEY) or {}).get("state") != REVIEW_AWAITING:
        metadata[REVIEW_KEY] = {"state": REVIEW_AWAITING, "requested_by": current_user.id,
                                "requested_at": utc_now().isoformat()}
        version.publish_metadata = metadata
        db.add(AuditLog(user_id=current_user.id, action="flow_version_review_requested",
                        resource_type="flow_definition_version", resource_id=version.id,
                        project_id=flow.project_id,
                        details={"flow_id": flow.id, "version": version.version}))
        await db.flush()
    return await get_flow_definition(db, flow_id=flow.id)


__all__ = ["NOT_A_DRAFT", "NOT_THE_AUTHOR", "REVIEW_NOT_NEEDED", "request_review"]
