"""The trigger outbox: one row per change that may start a flow, written in the producer's transaction, and one
delivery per flow it reached (started, refused or skipped, with the reason)."""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Index, String, UniqueConstraint, event
from sqlalchemy.orm import Mapper

from ...db import Base
from ...db.workspace_bound import WorkspaceBound
from ...time_utils import utc_now


class TriggerEvent(WorkspaceBound, Base):
    __tablename__ = "trigger_events"
    __table_args__ = (
        UniqueConstraint("project_id", "dedupe_key", name="uq_trigger_events_dedupe"),
        Index("ix_trigger_events_pending", "dispatched_at", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    type = Column(String(160), nullable=False)
    source = Column(String(200), nullable=False, default="")
    occurred_at = Column(DateTime, nullable=False, default=utc_now)
    subject_kind = Column(String(60), nullable=False, default="")
    subject_id = Column(String(200), nullable=False, default="")
    dedupe_key = Column(String(400), nullable=False)
    data = Column(JSON, nullable=False, default=dict)
    external = Column(Boolean, nullable=False, default=False)
    verified = Column(String(40), nullable=True)
    classification = Column(String(40), nullable=True)
    caused_by_run = Column(String(36), nullable=True)
    caused_by_session = Column(String(36), nullable=True)
    # A change seen through one person's access reaches only that person's flows.
    audience = Column(String(36), nullable=True)
    bulk = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    claimed_by = Column(String(80), nullable=True)
    claimed_until = Column(DateTime, nullable=True)
    dispatched_at = Column(DateTime, nullable=True)


class TriggerDelivery(WorkspaceBound, Base):
    __tablename__ = "trigger_deliveries"
    __table_args__ = (UniqueConstraint("task_id", "event_id", name="uq_trigger_deliveries_flow_event"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    event_id = Column(String(36), ForeignKey("trigger_events.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    # starting | started | refused | skipped | waiting
    state = Column(String(20), nullable=False)
    reason = Column(String(400), nullable=True)
    task_run_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now, index=True)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)  # a start's age: since its claim


class SourceWatch(WorkspaceBound, Base):
    """Where one author's change watch on a bound source stands: the newest change seen and when it last looked."""

    __tablename__ = "source_watches"
    __table_args__ = (UniqueConstraint("project_id", "source_key", "owner_id", name="uq_source_watches_source"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    source_key = Column(String(200), nullable=False)
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False)  # whose access the source is read with
    # The newest updated_at seen (ISO, as the source wrote it) and the item ids seen at exactly that moment.
    high_water = Column(String(64), nullable=True)
    seen_ids = Column(JSON, nullable=False, default=list)
    last_polled_at = Column(DateTime, nullable=True)
    last_error = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)


@event.listens_for(Mapper, "after_configured")
def _register_work_item_events() -> None:
    # Work item events belong to the model: any process that maps the models (the app, a worker, a script) emits them.
    from ...services.flows.trigger_work_items import register_work_item_events

    register_work_item_events()


__all__ = ["SourceWatch", "TriggerDelivery", "TriggerEvent"]
