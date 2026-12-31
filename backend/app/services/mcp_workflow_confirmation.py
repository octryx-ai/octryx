"""The per-connection confirmation session behind ``workflow_select`` / ``workflow_confirm``. One confirmation covers
one workflow for one connection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..models import Approval, Session, User
from .agent_gateway.confirmation import (
    CONFIRMATION_ACTION_PREFIX,
    CONFIRMATION_PURPOSE,
    confirmation_scope_for_grant,
    confirmation_scope_for_session,
)
from .external_shadow_session import create_external_shadow_session
from .mcp_governed_caller import McpCaller
from .platform_links import public_origin, session_link


def _confirmation_scope(caller: McpCaller) -> str:
    if caller.session_key:
        return confirmation_scope_for_session(caller.session_key)
    return confirmation_scope_for_grant(caller.grant_id)


@dataclass(frozen=True, slots=True)
class WorkflowConfirmation:
    session: Session
    workflow_key: str

    def file_for(self, work_item_id: str) -> None:
        # The confirmed start continues with this Work item.
        metadata = dict(self.session.metadata_ or {})
        if metadata.get("work_item_id") != work_item_id:
            self.session.metadata_ = {**metadata, "work_item_id": work_item_id}
            flag_modified(self.session, "metadata_")

    async def latest(self, db: AsyncSession) -> Approval | None:
        action = CONFIRMATION_ACTION_PREFIX + self.workflow_key
        rows = await db.execute(
            select(Approval)
            .where(Approval.session_id == self.session.id, Approval.action == action)
            .order_by(Approval.created_at.desc())
            .limit(1)
        )
        return rows.scalars().first()

    def pending_answer(self, approval: Approval, *, work_item: str) -> dict[str, Any]:
        origin = public_origin()
        return {
            "state": "needs_confirmation",
            "reason": "workflow_requires_confirmation",
            "approval_id": approval.id,
            "workflow": {"workflow_key": self.workflow_key, "work_item": work_item, "execution_kind": "phased"},
            "confirm": {
                "in_platform": session_link(origin, self.session.id) if origin else None,
                "in_claude_code": {"tool": "workflow_confirm", "arguments": {"approval_id": approval.id}},
            },
        }


async def open_workflow_confirmation(
    db: AsyncSession, *, caller: McpCaller, user: User, workspace_id: str, workflow_key: str
) -> WorkflowConfirmation:
    scope = _confirmation_scope(caller)
    session = (
        await db.execute(
            select(Session)
            .where(
                Session.user_id == user.id,
                Session.project_id == workspace_id,
                Session.agent_type == "external_agent",
                Session.metadata_["purpose"].as_string() == CONFIRMATION_PURPOSE,
                Session.metadata_["confirmation_scope"].as_string() == scope,
                Session.metadata_["workflow_key"].as_string() == workflow_key,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if session is None:
        session = await create_external_shadow_session(
            db,
            user=user,
            project_id=workspace_id,
            grant_id=caller.grant_id,
            source_metadata={
                "purpose": CONFIRMATION_PURPOSE,
                "confirmation_scope": scope,
                "workflow_key": workflow_key,
                "summary": f"Confirmation of workflow '{workflow_key}' for an external agent session.",
            },
        )
    return WorkflowConfirmation(session=session, workflow_key=workflow_key)


def confirms_connection(session: Session | None, *, caller: McpCaller, workspace_id: str) -> bool:
    # Another connection's or Workspace's confirmation never counts, even for the same person.
    if session is None or session.project_id != workspace_id:
        return False
    metadata = session.metadata_ if isinstance(session.metadata_, dict) else {}
    return (metadata.get("purpose") == CONFIRMATION_PURPOSE
            and metadata.get("confirmation_scope") == _confirmation_scope(caller))


__all__ = ["WorkflowConfirmation", "confirms_connection", "open_workflow_confirmation"]
