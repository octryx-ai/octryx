"""The current human review of a confirmed statement, with optimistic concurrency."""
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, String

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class KnowledgeVerification(WorkspaceBound, Base):
    __tablename__ = "knowledge_verifications"

    case_id = Column(String(36), ForeignKey("knowledge_answer_corrections.id", ondelete="CASCADE"), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"))
    verified_key = Column(String(128), nullable=False)
    valid_until = Column(Date)
    retired = Column(Boolean, nullable=False, default=False)
    version = Column(String(36), nullable=False)
    reviewed_at = Column(DateTime, nullable=False, default=utc_now)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}
