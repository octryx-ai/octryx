"""The trigger outbox and the deliveries of its events to flows."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0029trigger_events"
down_revision: str | None = "a0028content_ner_languages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trigger_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("type", sa.String(160), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("subject_kind", sa.String(60), nullable=False),
        sa.Column("subject_id", sa.String(200), nullable=False),
        sa.Column("dedupe_key", sa.String(400), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("external", sa.Boolean(), nullable=False),
        sa.Column("verified", sa.String(40), nullable=True),
        sa.Column("classification", sa.String(40), nullable=True),
        sa.Column("caused_by_run", sa.String(36), nullable=True),
        sa.Column("caused_by_session", sa.String(36), nullable=True),
        sa.Column("bulk", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("claimed_by", sa.String(80), nullable=True),
        sa.Column("claimed_until", sa.DateTime(), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("project_id", "dedupe_key", name="uq_trigger_events_dedupe"),
    )
    op.create_index("ix_trigger_events_project_id", "trigger_events", ["project_id"])
    op.create_index("ix_trigger_events_pending", "trigger_events", ["dispatched_at", "created_at"])
    op.create_table(
        "trigger_deliveries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("event_id", sa.String(36), sa.ForeignKey("trigger_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(400), nullable=True),
        sa.Column("task_run_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("task_id", "event_id", name="uq_trigger_deliveries_flow_event"),
    )
    op.create_index("ix_trigger_deliveries_project_id", "trigger_deliveries", ["project_id"])
    op.create_index("ix_trigger_deliveries_event_id", "trigger_deliveries", ["event_id"])
    op.create_index("ix_trigger_deliveries_task_id", "trigger_deliveries", ["task_id"])
    op.create_index("ix_trigger_deliveries_created_at", "trigger_deliveries", ["created_at"])


def downgrade() -> None:
    for name in ("created_at", "task_id", "event_id", "project_id"):
        op.drop_index(f"ix_trigger_deliveries_{name}", table_name="trigger_deliveries")
    op.drop_table("trigger_deliveries")
    op.drop_index("ix_trigger_events_pending", table_name="trigger_events")
    op.drop_index("ix_trigger_events_project_id", table_name="trigger_events")
    op.drop_table("trigger_events")
