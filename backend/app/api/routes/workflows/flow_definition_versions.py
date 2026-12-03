"""Publishing, review, unpublishing and running of flow definition versions and capabilities. A run without a Workspace
is 409 ``needs_configuration`` before anything is written."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.flow_definitions import publish_flow_definition_version
from ....services.flow_publish_review import request_review, require_version_publisher

router = APIRouter()


@router.post("/versions/{version_id}/publish")
async def post_publish_flow_definition_version(
    version_id: str,
    payload: dict | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    installation_admin = await require_version_publisher(db, current_user, version_id, publishing=True)
    body = payload if isinstance(payload, dict) else {}
    # Publish metadata (a test fixture marker, …) is an installation admin's to set, never a Workspace admin's.
    metadata = body.get("publish_metadata") if isinstance(body.get("publish_metadata"), dict) else body
    result = await publish_flow_definition_version(
        db,
        version_id=version_id,
        current_user=current_user,
        publish_metadata=metadata if installation_admin else None,
    )
    await db.commit()
    return result


@router.post("/versions/{version_id}/request-review")
async def post_request_flow_version_review(
    version_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The author asks for their version's review (four-eyes)."""
    await require_version_publisher(db, current_user, version_id, publishing=False)
    result = await request_review(db, version_id=version_id, current_user=current_user)
    await db.commit()
    return result


