"""Who may publish a version that runs in phases, a workflow or a fragment: an admin other than its author. Shipped
seeds and an author's own self-publishable flow are exempt."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FlowDefinition, FlowDefinitionVersion, User
from ...time_utils import utc_now

REVIEW_KEY = "review"
REVIEW_AWAITING = "awaiting_approval"
REVIEW_APPROVED = "approved"
WORKFLOW_FOUR_EYES_REASON = "workflow_four_eyes"


def _definition(version: FlowDefinitionVersion) -> dict[str, Any]:
    return dict(version.definition_json or {})


def is_shipped_seed(version: FlowDefinitionVersion) -> bool:
    from ..flow_seed_contract import SEED_MARKER, definition_digest
    from .canvas_layout import LAYOUT_KEY
    from .fragments.store import is_fragment, is_seeded_fragment

    definition = _definition(version)
    if is_fragment(definition):
        return is_seeded_fragment(version)  # the API strips the fragment marker on create and on every draft
    settings = dict(version.runtime_settings or {})
    if settings.get("seed") != SEED_MARKER or not settings.get("seed_digest"):
        return False
    shipped = str(settings["seed_digest"])
    return shipped in {definition_digest(definition),
                       definition_digest({key: value for key, value in definition.items() if key != LAYOUT_KEY})}


def needs_four_eyes(version: FlowDefinitionVersion) -> bool:
    from .fragments.store import is_fragment
    from .graph import is_phased_definition

    definition = _definition(version)
    return (is_fragment(definition) or is_phased_definition(definition)) and not is_shipped_seed(version)


def _refusal(version: FlowDefinitionVersion) -> HTTPException:
    from .fragments.store import FOUR_EYES_REASON, is_fragment

    if is_fragment(_definition(version)):
        return HTTPException(status_code=409, detail={
            "reason": FOUR_EYES_REASON,
            "message": "A fragment version is published by an admin other than its author.",
        })
    return HTTPException(status_code=409, detail={
        "reason": WORKFLOW_FOUR_EYES_REASON,
        "message": "A workflow version is published by an admin other than its author: request a review, then a "
                   "second admin publishes it.",
    })


async def author_may_self_publish(db: AsyncSession, version: FlowDefinitionVersion) -> bool:
    # The one decision the four-eyes check and the flow editor share; a Post counts only to places the author bound.
    from .self_publish import self_publishable
    from .sources.post_targets import own_post_targets, post_nodes

    definition = _definition(version)
    own: frozenset[str] = frozenset()
    if post_nodes(definition):
        project_id = await db.scalar(select(FlowDefinition.project_id).where(FlowDefinition.id == version.flow_id))
        own = await own_post_targets(db, version.created_by, project_id)
    return self_publishable(definition, own_targets=own)


async def require_publish_four_eyes(
    db: AsyncSession, version: FlowDefinitionVersion, current_user: User, *, shipped: bool = False,
    self_publish: bool = False,
) -> dict[str, Any]:
    # The approval keys are written after caller metadata, so a request body never sets its own approval.
    if shipped or not needs_four_eyes(version):
        return {}
    # Only the flows paths ask for this, and only a definition of the closed shape gets it.
    if self_publish and await author_may_self_publish(db, version):
        return {"approval_mode": "author_self_publish", "four_eyes_status": "not_required_self_publishable_flow"}
    from ..governance.four_eyes import decide_four_eyes, record_self_approval_audit

    decision = await decide_four_eyes(db, version.created_by, current_user.id, authors=[version.created_by])
    if not decision.approved:
        raise _refusal(version)
    project_id = await db.scalar(select(FlowDefinition.project_id).where(FlowDefinition.id == version.flow_id))
    record_self_approval_audit(db, decision, resource_type="flow_definition_version", resource_id=version.id,
                               approval_id=version.id, project_id=project_id)
    review = dict(dict(version.publish_metadata or {}).get(REVIEW_KEY) or {})
    review.update(state=REVIEW_APPROVED, approved_by=current_user.id, approved_at=utc_now().isoformat(),
                  approval_mode=decision.approval_mode)
    return {"approval_mode": decision.approval_mode, "four_eyes_status": decision.status, REVIEW_KEY: review}


async def publish_permission(db: AsyncSession, version: FlowDefinitionVersion, user_id: str) -> dict[str, Any]:
    if not needs_four_eyes(version):
        return {"can_publish": True, "publish_reason": ""}
    from ..governance.four_eyes import decide_four_eyes

    decision = await decide_four_eyes(db, version.created_by, user_id, authors=[version.created_by])
    if decision.approved:
        return {"can_publish": True, "publish_reason": ""}
    return {"can_publish": False,
            "publish_reason": "A second admin publishes this: four-eyes is on for this platform. Request publishing."}


__all__ = [
    "REVIEW_APPROVED",
    "REVIEW_AWAITING",
    "REVIEW_KEY",
    "WORKFLOW_FOUR_EYES_REASON",
    "author_may_self_publish",
    "is_shipped_seed",
    "needs_four_eyes",
    "publish_permission",
    "require_publish_four_eyes",
]
