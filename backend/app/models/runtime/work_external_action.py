"""Durable intent and receipt for a write outside a work item's transaction."""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, String, UniqueConstraint

from ...orm import Base
from ...orm.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class WorkExternalAction(WorkspaceBound, Base):
    __workspace_column__ = None
    __workspace_owners__ = {"work_item_id": "work_items"}
    __tablename__ = "work_external_actions"
    __table_args__ = (
        UniqueConstraint("active_item_id", name="uq_work_external_actions_active"),
        Index("ix_work_external_actions_history", "work_item_id", "created_at"),
    )

    id = Column(String(36), primary_key=True)
    work_item_id = Column(String(36), ForeignKey("work_items.id"), nullable=False)
    # Only completion or explicit reconciliation releases the slot. Expiry alone cannot prove non-delivery.
    active_item_id = Column(String(36), nullable=True)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    target = Column(String(64), nullable=False)
    state = Column(String(32), nullable=False)
    receipt = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
