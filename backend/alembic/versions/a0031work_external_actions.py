"""Reconcile tracker writes independently of the work item's transaction."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0031work_external_actions"
down_revision: str | None = "a0030source_watches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "work_external_actions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("work_item_id", sa.String(36), sa.ForeignKey("work_items.id"), nullable=False),
        sa.Column("active_item_id", sa.String(36), nullable=True),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("target", sa.String(64), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("active_item_id", name="uq_work_external_actions_active"),
    )
    op.create_index("ix_work_external_actions_history", "work_external_actions", ["work_item_id", "created_at"])


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("LOCK TABLE work_external_actions IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM work_external_actions WHERE active_item_id IS NOT NULL")):
        raise RuntimeError("Reconcile pending external actions before downgrading")
    op.drop_index("ix_work_external_actions_history", table_name="work_external_actions")
    op.drop_table("work_external_actions")
