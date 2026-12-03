"""Workspace integrations: another application's own principal in one Workspace, and the keys it holds."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0020workspace_integrations"
down_revision: str | None = "a0019gateway_refusal"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_integrations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("principal_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_workspace_integrations_project_id", "workspace_integrations", ["project_id"])
    with op.batch_alter_table("api_keys") as batch:
        batch.add_column(sa.Column("integration_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_api_keys_integration_id", "workspace_integrations", ["integration_id"], ["id"])
        batch.create_index("ix_api_keys_integration_id", ["integration_id"])


def downgrade() -> None:
    with op.batch_alter_table("api_keys") as batch:
        batch.drop_index("ix_api_keys_integration_id")
        batch.drop_constraint("fk_api_keys_integration_id", type_="foreignkey")
        batch.drop_column("integration_id")
    op.drop_index("ix_workspace_integrations_project_id", table_name="workspace_integrations")
    op.drop_table("workspace_integrations")
