"""Invocations: work another application started through the API, with its status, result and callback; an
integration's callback hosts, callback secret and daily cost cap."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0021invocations"
down_revision: str | None = "a0020workspace_integrations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workspace_integrations") as batch:
        batch.add_column(sa.Column("callback_hosts", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("callback_secret_encrypted", sa.Text(), nullable=True))
        batch.add_column(sa.Column("daily_cost_cap_usd", sa.Numeric(12, 2), nullable=True))
    op.create_table(
        "invocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("integration_id", sa.String(36), sa.ForeignKey("workspace_integrations.id"), nullable=True),
        sa.Column("api_key_id", sa.String(36), nullable=True),
        sa.Column("target_kind", sa.String(20), nullable=False),
        sa.Column("target_key", sa.String(180), nullable=False),
        sa.Column("input", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("reason", sa.JSON(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=True),
        sa.Column("task_run_id", sa.String(36), nullable=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("sessions.id"), nullable=True),
        sa.Column("device_job_id", sa.String(40), nullable=True),
        sa.Column("callback_url", sa.String(1000), nullable=True),
        sa.Column("callback_state", sa.String(20), nullable=True),
        sa.Column("callback_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("callback_next_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("requested_by_user_id", "idempotency_key", name="uq_invocations_requester_idempotency"),
    )
    op.create_index("ix_invocations_project_id", "invocations", ["project_id"])
    op.create_index("ix_invocations_status", "invocations", ["status"])
    op.create_index("ix_invocations_callback_due", "invocations", ["callback_state", "callback_next_at"])


def downgrade() -> None:
    op.drop_index("ix_invocations_callback_due", table_name="invocations")
    op.drop_index("ix_invocations_status", table_name="invocations")
    op.drop_index("ix_invocations_project_id", table_name="invocations")
    op.drop_table("invocations")
    with op.batch_alter_table("workspace_integrations") as batch:
        batch.drop_column("daily_cost_cap_usd")
        batch.drop_column("callback_secret_encrypted")
        batch.drop_column("callback_hosts")
