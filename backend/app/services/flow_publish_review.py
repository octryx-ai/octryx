"""Which person may publish a flow version or ask for its review. The four-eyes rule (``workflow_runs``) and the review
request (``flow_definitions``) keep their earlier names here."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import FlowDefinition, FlowDefinitionVersion, User
from .flow_definitions.review import NOT_A_DRAFT, NOT_THE_AUTHOR, REVIEW_NOT_NEEDED, request_review
from .workflow_runs.version_four_eyes import (
    REVIEW_APPROVED,
    REVIEW_AWAITING,
    REVIEW_KEY,
    WORKFLOW_FOUR_EYES_REASON,
    author_may_self_publish,
    is_shipped_seed,
    needs_four_eyes,
    publish_permission,
    require_publish_four_eyes,
)


def _only_a_line_of_blocks(version: FlowDefinitionVersion) -> bool:
    # Nothing beside the blocks: a trigger, budget or setting added elsewhere stays the installation admins' to review.
    from .flows.blocks import blocks_of, compile_blocks

    line = blocks_of(version.definition_json)
    return (line is not None and dict(version.definition_json or {}) == compile_blocks(line, checked=False)
            and not version.runtime_settings
            and not version.policy_bindings)


async def require_version_publisher(db: AsyncSession, user: User, version_id: str, *, publishing: bool) -> bool:
    # An installation admin (True); for a Workspace's flow of blocks also an admin of that Workspace (its four-eyes
    # second person, so never the version's own author when publishing). Any other workflow stays the installation
    # admins'; self-approval where the platform allows it stays theirs too.
    from app.services.authorization.authority import is_global_admin

    from .access_control import get_project_role_for_user
    from .flow_access.authoring import ADMIN_ROLES

    if await is_global_admin(db, user.id):
        return True
    version = await db.get(FlowDefinitionVersion, str(version_id or ""))
    project_id = await db.scalar(select(FlowDefinition.project_id).where(FlowDefinition.id == version.flow_id)) \
        if version is not None else None
    if (not project_id or not _only_a_line_of_blocks(version) or (publishing and version.created_by == user.id)
            or await get_project_role_for_user(db, user.id, project_id) not in ADMIN_ROLES):
        raise HTTPException(status_code=403, detail="Admin access required")
    return False


__all__ = [
    "NOT_A_DRAFT",
    "NOT_THE_AUTHOR",
    "REVIEW_APPROVED",
    "REVIEW_AWAITING",
    "REVIEW_KEY",
    "REVIEW_NOT_NEEDED",
    "WORKFLOW_FOUR_EYES_REASON",
    "author_may_self_publish",
    "is_shipped_seed",
    "needs_four_eyes",
    "publish_permission",
    "request_review",
    "require_publish_four_eyes",
    "require_version_publisher",
]
