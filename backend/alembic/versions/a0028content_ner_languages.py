"""A Workspace's named-entity languages: the opt-in list the person and place detectors run with."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0028content_ner_languages"
down_revision: str | None = "a0027worker_delegations_dropped"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_content_ner",
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("languages", sa.String(length=40), nullable=False),
        sa.Column("updated_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workspace_id"),
    )


def downgrade() -> None:
    op.drop_table("workspace_content_ner")
