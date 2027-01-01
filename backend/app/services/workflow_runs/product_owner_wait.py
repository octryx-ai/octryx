"""A confirmation the platform prepares but never gives: ``config.auto_accept: "product_owner"``."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ...time_utils import utc_now
from ..workflow_run_contracts.spec_approval import (
    RULE_PRODUCT_OWNER,
    RULE_REVIEW_PASSED,
    SPEC_APPROVAL_CONFIG_KEY,
    normalize_spec_approval,
)
from .records import record_event

REASON_SPEC_APPROVAL = "spec_approval"
REASON_PRODUCT_OWNER = "product_owner_approval"
EVENT_WAITING_FOR_PRODUCT_OWNER = "waiting_for_product_owner"
NOTIFICATION_TYPE = "workflow_run_spec_approval"
WORKSPACE_OPT_IN = f"Workspace setting {SPEC_APPROVAL_CONFIG_KEY}: {RULE_REVIEW_PASSED}"


async def workspace_accepts_review(db: AsyncSession, run: WorkflowRun) -> bool:
    if not run.project_id:
        return False
    from ...models import Project

    project = await db.get(Project, run.project_id)
    config = project.config if project is not None and isinstance(project.config, dict) else {}
    return config.get(SPEC_APPROVAL_CONFIG_KEY) == RULE_REVIEW_PASSED


def studio_address(run_id: str) -> str:
    return f"/chat?area=work&work_view=spec_studio&run_id={run_id}"


def _has_studio(run: WorkflowRun) -> bool:
    from .spec_studio.service import artefact_of

    return artefact_of(run) is not None


def _text(run: WorkflowRun, studio: bool, why: str) -> tuple[str, str]:
    if studio:
        title = f"Spec ready for your approval: {run.title}"
        body = ("The specification waits for your approval in the Spec Studio: decide the open questions, comment "
                "on the mock and approve, or send it back with your answers.")
    else:
        title = f"Your decision: {run.title}"
        body = "The run waits for your decision in its run card."
    return title, f"{body}\n\nPlatform check: {why}" if why else body


async def wait_for_product_owner(db: AsyncSession, run: WorkflowRun, node: Any, *, why: str = "") -> bool:
    state = dict(run.node_state or {})
    waiting = dict(state.get("waiting") or {})
    if waiting.get("product_owner_notified"):
        return False
    studio = _has_studio(run)
    reason = REASON_SPEC_APPROVAL if studio else REASON_PRODUCT_OWNER
    recipient = run.responsible_user_id or run.requested_by
    title, body = _text(run, studio, why)
    link = studio_address(run.id) if studio else f"/workflow-runs/{run.id}"
    from .execution_authority import person_may_act, requester_may_act

    if not await requester_may_act(db, run):
        return False
    if recipient != run.requested_by and not await person_may_act(db, recipient, run.project_id):
        return False
    waiting.update(reason=reason, question=body.split("\n\n")[0], product_owner_notified=utc_now().isoformat())
    if studio:
        waiting["title"] = "Waiting for spec approval"
    run.node_state = {**state, "waiting": waiting}
    if recipient:
        from ..team_notification.service import create_notification

        await create_notification(db, user_id=recipient, notification_type=NOTIFICATION_TYPE, title=title[:200],
                                  body=body, link=link, project_id=run.project_id)
    record_event(db, run, EVENT_WAITING_FOR_PRODUCT_OWNER, node_id=getattr(node, "id", run.current_node_id),
                 detail={"reason": reason, "why": why, "notified": bool(recipient), "link": link})
    return False


__all__ = ["EVENT_WAITING_FOR_PRODUCT_OWNER", "NOTIFICATION_TYPE", "REASON_PRODUCT_OWNER", "REASON_SPEC_APPROVAL",
           "RULE_PRODUCT_OWNER", "SPEC_APPROVAL_CONFIG_KEY", "WORKSPACE_OPT_IN", "normalize_spec_approval",
           "studio_address", "wait_for_product_owner", "workspace_accepts_review"]
