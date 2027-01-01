"""Handler for inbound replies to proactive Teams conversations."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..content_fencing.untrusted import untrusted_section
from ..data_access import Viewer, run_as
from ..project import get_project_config
from ..run_capability.declared import resumed_run_capability_metadata
from ..secret_scan import contains_secret
from .reply_tools import ReplyToolLookup

logger = logging.getLogger(__name__)


async def check_proactive_reply(
    db: AsyncSession,
    conversation_id: str,
    content: str,
    sender_id: str,
) -> dict[str, Any] | None:
    from ...models.integration.proactive_conversation import ProactiveConversation

    result = await db.execute(
        select(ProactiveConversation).where(
            ProactiveConversation.conversation_id == conversation_id,
            ProactiveConversation.status == "pending",
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        return None

    # Check expiry
    if conv.expires_at and datetime.now(UTC) > conv.expires_at:
        conv.status = "expired"
        await db.commit()
        return None

    # Store the answer
    conv.answer = content
    conv.status = "answered"
    conv.answered_at = datetime.now(UTC)
    await db.commit()

    logger.info(
        "Proactive reply received for ticket %s from %s (session=%s)",
        conv.ticket_id,
        conv.reporter_email,
        conv.session_id,
    )

    return {
        "matched": True,
        "ticket_id": conv.ticket_id,
        "session_id": conv.session_id,
        "question": conv.question,
        "answer": content,
        "reporter_email": conv.reporter_email,
        "project_id": conv.project_id,
    }


async def process_proactive_reply(
    db: AsyncSession,
    match: dict[str, Any], *, reply_tool: ReplyToolLookup,
) -> str | None:
    ticket_id = match["ticket_id"]
    session_id = match["session_id"]
    answer = match["answer"]
    project_id = match["project_id"]

    # An emergency stop holds machine work in its scope: no external comment and no resumed agent run until an admin
    # lifts it (the resume runs as a fire-and-forget task outside the scheduler's gate).
    from ..operations.emergency_stop import new_starts_held

    if await new_starts_held(db, project_id or None):
        logger.info("Proactive reply for ticket %s not processed: emergency stop", ticket_id)
        return (f"⏸️ Thanks! Automation is paused right now, so your answer for ticket **{ticket_id}** was not "
                "processed. Please answer again once it is running.")

    # 1. The reporter's answer as a ticket comment: an external write, only under the Workspace opt-in.
    commented = await _comment_on_ticket(
        db, ticket_id=ticket_id, session_id=session_id, project_id=project_id, answer=answer, reply_tool=reply_tool
    )

    # 2. Resume the agent session by injecting the answer as a user message
    if session_id:
        try:
            await _resume_agent_session(db, session_id, ticket_id, answer)
        except Exception:
            logger.exception("Failed to resume agent session %s", session_id)

    if commented:
        return (
            f"✅ Thanks! Your answer was added to ticket **{ticket_id}** "
            f"and is being processed now."
        )
    return f"✅ Thanks! Your answer for ticket **{ticket_id}** was received and is being processed now."


def _reply_policy():
    from app.connector_registry import provider_modules

    policies = provider_modules(point="channels.reply")
    return next(iter(policies.values())) if len(policies) == 1 else None


async def _comment_on_ticket(
    db: AsyncSession, *, ticket_id: str, session_id: str | None, project_id: str, answer: str,
    reply_tool: ReplyToolLookup,
) -> bool:
    try:
        policy = _reply_policy()
        if policy is None:
            return False
        comment_tool = reply_tool(policy.COMMENT_TOOL)
        if not comment_tool or not session_id:
            return False
        project_config = {**await get_project_config(project_id, db), "project_id": project_id}
        decision = policy.decide(project_config)
        if not decision.allowed:
            logger.info("Proactive reply not commented on ticket %s: %s", ticket_id, decision.reason)
            return False

        from app.tool_contracts.context import ToolContext

        from ..named_connections.tool_routing import routed_execute
        from ..run_capability.direct_dispatch import execute_with_capability_check
        from ..run_capability.worker_profiles import worker_tool_context_state

        # The Workspace's merged connector config and the session: the comment runs on the connection
        # of the ticket's project, exactly as a chat call would, never on a borrowed one.
        # No admin role: this posts one reporter answer under the Workspace's own opt-in; the worker profile and the
        # connection's allowlist bound it, never a platform role.
        ctx = ToolContext(
            user_id="system",
            project_ids=[project_id],
            roles=[],
            session_id=session_id,
            project_config=project_config,
            db=db,
            run_capability=worker_tool_context_state("proactive_teams_reply"),
        )
        if contains_secret(answer):
            logger.info("Proactive reply not commented on ticket %s: secret_detected", ticket_id)
            return False
        comment_text = (
            f"*Reporter's answer (via Teams):*\n\n"
            f"{answer}\n\n"
            f"_(Recorded automatically from a proactive question)_"
        )
        result = await routed_execute(
            comment_tool.name,
            {"ticket_id": ticket_id, "body": comment_text},
            ctx,
            lambda params, context: execute_with_capability_check(comment_tool, params, context),
        )
    except Exception:
        logger.exception("Failed to comment proactive reply on ticket %s", ticket_id)
        return False
    if isinstance(result, dict) and result.get("error"):
        logger.warning("Proactive reply not commented on ticket %s: %s", ticket_id, result.get("code") or "refused")
        return False
    logger.info("Proactive reply commented on ticket %s", ticket_id)
    return True


async def _resume_agent_session(
    db: AsyncSession,
    session_id: str,
    ticket_id: str,
    answer: str,
) -> None:
    from ...models.session.session import Session

    session = await db.get(Session, session_id)
    if not session:
        logger.warning("Cannot resume session %s — not found", session_id)
        return

    # Inject the answer as a user message into the session
    # The reply is the reporter's own text: an untrusted block, never the session owner's instruction.
    inject_content = (
        "[Proactive follow-up answered] The reporter answered the question about the ticket.\n"
        f"{untrusted_section('reporter reply', {'ticket_id': ticket_id, 'answer': answer}, source='the reporter')}\n"
        "Please continue working on the ticket."
    )

    # Mark session as active for continuation
    metadata = dict(session.metadata_ or {})
    metadata["proactive_reply_received"] = True
    metadata["proactive_reply_ticket"] = ticket_id
    # The continuation resumes under the class the session's own run recorded.
    metadata.update(resumed_run_capability_metadata(metadata))
    session.metadata_ = metadata
    session.status = "active"
    await db.commit()

    # The continuation runs in the background
    import asyncio

    continuation = _run_agent_continuation(session_id, session, inject_content, db)
    asyncio.create_task(run_as(Viewer(session.user_id), continuation))

    logger.info("Agent session %s resumed with proactive reply for ticket %s", session_id, ticket_id)


async def _run_agent_continuation(session_id: str, session, user_message: str, db: AsyncSession) -> None:
    # The answer becomes the session's next runner turn (its prompt is the turn's user message).
    from ...db import core as db_core
    from ..devices.agent_runtime import runner_turn

    try:
        async with db_core.async_session_factory() as turn_db:
            await runner_turn(turn_db, user_id=session.user_id, prompt=user_message, session_id=session_id)
        logger.info("Agent continuation completed for session %s", session_id)
    except Exception:
        logger.exception("Agent continuation failed for session %s", session_id)

