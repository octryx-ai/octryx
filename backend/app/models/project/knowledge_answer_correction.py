"""A person's correction of one quoted statement in an answer, bound to the evidence that supports it."""

from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, String, Text, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class CorrectionState(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


class CorrectionCategory(StrEnum):
    # What is wrong with the quoted statement.

    CAUSE = "cause"
    VALUE = "value"
    VALIDITY = "validity"
    SOURCE = "source"
    OTHER = "other"


MAX_CORRECTION_TEXT_CHARS = 2000


def _uuid() -> str:
    return str(uuid.uuid4())


class KnowledgeAnswerCorrection(WorkspaceBound, Base):
    # A draft is its author's alone; a confirmed row is a regression case of its Workspace.

    __tablename__ = "knowledge_answer_corrections"
    __table_args__ = (
        UniqueConstraint(
            "message_id", "user_id", "project_id", "fingerprint", name="uq_knowledge_answer_corrections_content"
        ),
        CheckConstraint("state IN ('draft', 'confirmed')", name="ck_knowledge_answer_corrections_state"),
        CheckConstraint(
            "category IN ('cause', 'value', 'validity', 'source', 'other')",
            name="ck_knowledge_answer_corrections_category",
        ),
        Index("ix_knowledge_answer_corrections_workspace", "project_id", "state", "evidence_key"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    # The quote is a copy of the chat's text, so it goes when the message is deleted.
    message_id = Column(String(36), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quote = Column(Text, nullable=False)
    correction = Column(Text, nullable=False)
    evidence_key = Column(String(128), nullable=False)
    answer_hash = Column(String(64), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    category = Column(String(20), nullable=False, default=CorrectionCategory.OTHER.value, server_default="other")
    state = Column(String(20), nullable=False, default=CorrectionState.DRAFT.value)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    confirmed_at = Column(DateTime, nullable=True)


__all__ = ["MAX_CORRECTION_TEXT_CHARS", "CorrectionCategory", "CorrectionState", "KnowledgeAnswerCorrection"]
