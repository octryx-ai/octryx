"""Where each author's change watch on a bound source stands; a watched change reaches only that author's flows."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0030source_watches"
down_revision: str | None = "a0029trigger_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_watches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("source_key", sa.String(200), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("high_water", sa.String(64), nullable=True),
        sa.Column("seen_ids", sa.JSON(), nullable=False),
        sa.Column("last_polled_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("project_id", "source_key", "owner_id", name="uq_source_watches_source"),
    )
    op.create_index("ix_source_watches_project_id", "source_watches", ["project_id"])
    with op.batch_alter_table("trigger_events") as batch:
        batch.add_column(sa.Column("audience", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("trigger_events") as batch:
        batch.drop_column("audience")
    op.drop_index("ix_source_watches_project_id", table_name="source_watches")
    op.drop_table("source_watches")
