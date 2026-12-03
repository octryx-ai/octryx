"""Where a flow may post: the Teams channels people bound to a Workspace through the Octryx bot."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0022flow_post_targets"
down_revision: str | None = "a0021invocations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "flow_post_targets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("reference", sa.String(700), nullable=False),
        sa.Column("channel_config_id", sa.Integer(), sa.ForeignKey("channel_configs.id"), nullable=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("classification_ceiling", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("project_id", "reference", name="uq_flow_post_targets_reference"),
    )
    op.create_index("ix_flow_post_targets_project_id", "flow_post_targets", ["project_id"])
    op.create_index("ix_flow_post_targets_channel_config_id", "flow_post_targets", ["channel_config_id"])
    op.create_index("ix_flow_post_targets_owner_user_id", "flow_post_targets", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_flow_post_targets_owner_user_id", table_name="flow_post_targets")
    op.drop_index("ix_flow_post_targets_channel_config_id", table_name="flow_post_targets")
    op.drop_index("ix_flow_post_targets_project_id", table_name="flow_post_targets")
    op.drop_table("flow_post_targets")
