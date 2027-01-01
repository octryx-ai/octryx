import uuid

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


def uuid_pk() -> str:
    return str(uuid.uuid4())


class Invocation(WorkspaceBound, Base):
    __tablename__ = "invocations"
    __table_args__ = (
        UniqueConstraint("requested_by_user_id", "idempotency_key", name="uq_invocations_requester_idempotency"),
        Index("ix_invocations_project_id", "project_id"),
        Index("ix_invocations_status", "status"),
        Index("ix_invocations_callback_due", "callback_state", "callback_next_at"),
    )

    id = Column(String(36), primary_key=True, default=uuid_pk)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    requested_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    integration_id = Column(String(36), ForeignKey("workspace_integrations.id"), nullable=True)
    api_key_id = Column(String(36), nullable=True)
    target_kind = Column(String(20), nullable=False)
    target_key = Column(String(180), nullable=False)
    input = Column(JSON, default=dict, nullable=False)
    idempotency_key = Column(String(120), nullable=True)
    status = Column(String(30), nullable=False)
    reason = Column(JSON, nullable=True)
    result = Column(JSON, nullable=True)
    workflow_run_id = Column(String(36), nullable=True)
    task_run_id = Column(String(36), nullable=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=True)
    device_job_id = Column(String(40), nullable=True)
    callback_url = Column(String(1000), nullable=True)
    callback_state = Column(String(20), nullable=True)
    callback_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    callback_next_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    finished_at = Column(DateTime, nullable=True)
