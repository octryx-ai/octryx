"""A person's own records that a privacy deletion removes outright: their API invocations, personal memory, unconfirmed
answer corrections and the team facts counted under their identifiers."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import KnowledgeMemoryItem, User
from ...models.integration import Invocation
from ...models.project.knowledge_answer_correction import CorrectionState, KnowledgeAnswerCorrection
from ..observability.team_facts_erasure import erase_user_facts


# The account is anonymised, never deleted, so no ON DELETE CASCADE fires: personal memory in every state goes here.
async def delete_personal_records(db: AsyncSession, user_id: str) -> None:
    from ..knowledge.memory.feedback_capture import erase_forgotten_feedback_texts

    await db.execute(delete(Invocation).where(Invocation.requested_by_user_id == user_id))
    user = await db.get(User, user_id)
    if user is not None:  # before its identities and names, which the facts' keys are made from, are gone
        await erase_user_facts(db, user)
    # Drafts in a chat that was handed over outlive the person's own sessions; confirmed cases are the Workspace's.
    await db.execute(delete(KnowledgeAnswerCorrection).where(
        KnowledgeAnswerCorrection.user_id == user_id, KnowledgeAnswerCorrection.state == CorrectionState.DRAFT.value))
    owned = KnowledgeMemoryItem.owner_user_id == user_id
    ids = list((await db.execute(select(KnowledgeMemoryItem.id).where(owned))).scalars())
    if ids:
        await erase_forgotten_feedback_texts(db, ids)
        await db.execute(delete(KnowledgeMemoryItem).where(owned))


__all__ = ["delete_personal_records"]
