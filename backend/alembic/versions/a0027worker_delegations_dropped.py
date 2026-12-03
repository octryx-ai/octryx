"""Drop ``worker_delegations``: child sessions (``services/session/children``) replace worker delegation, and no code
reads or writes the table any more."""

# ruff: noqa: E501 - generated schema: one statement per line

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0027worker_delegations_dropped"
down_revision: str | None = "a0026team_agent_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_worker_delegations_to_worker_id"), table_name="worker_delegations")
    op.drop_index("ix_worker_delegations_to_status", table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_task_run_id"), table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_status"), table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_source_session_id"), table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_required_domain"), table_name="worker_delegations")
    op.drop_index("ix_worker_delegations_project_status", table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_project_id"), table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_from_worker_id"), table_name="worker_delegations")
    op.drop_index("ix_worker_delegations_from_created", table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_delegated_session_id"), table_name="worker_delegations")
    op.drop_index(op.f("ix_worker_delegations_created_at"), table_name="worker_delegations")
    op.drop_table("worker_delegations")


def downgrade() -> None:
    op.create_table(
        "worker_delegations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("from_worker_id", sa.String(length=36), nullable=False),
        sa.Column("to_worker_id", sa.String(length=36), nullable=False),
        sa.Column("source_session_id", sa.String(length=36), nullable=True),
        sa.Column("delegated_session_id", sa.String(length=36), nullable=True),
        sa.Column("task_run_id", sa.String(length=36), nullable=True),
        sa.Column("required_domain", sa.String(length=50), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("requested_action", sa.String(length=50), nullable=False),
        sa.Column("context_summary", sa.Text(), nullable=True),
        sa.Column("context_payload", sa.JSON(), nullable=True),
        sa.Column("auto_selected", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_note", sa.Text(), nullable=True),
        sa.Column("completion_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["delegated_session_id"],
            ["sessions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["from_worker_id"],
            ["agent_workers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_session_id"],
            ["sessions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_run_id"],
            ["task_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["to_worker_id"],
            ["agent_workers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_worker_delegations_created_at"), "worker_delegations", ["created_at"], unique=False)
    op.create_index(
        op.f("ix_worker_delegations_delegated_session_id"), "worker_delegations", ["delegated_session_id"], unique=False
    )
    op.create_index(
        "ix_worker_delegations_from_created", "worker_delegations", ["from_worker_id", "created_at"], unique=False
    )
    op.create_index(
        op.f("ix_worker_delegations_from_worker_id"), "worker_delegations", ["from_worker_id"], unique=False
    )
    op.create_index(op.f("ix_worker_delegations_project_id"), "worker_delegations", ["project_id"], unique=False)
    op.create_index(
        "ix_worker_delegations_project_status", "worker_delegations", ["project_id", "status"], unique=False
    )
    op.create_index(
        op.f("ix_worker_delegations_required_domain"), "worker_delegations", ["required_domain"], unique=False
    )
    op.create_index(
        op.f("ix_worker_delegations_source_session_id"), "worker_delegations", ["source_session_id"], unique=False
    )
    op.create_index(op.f("ix_worker_delegations_status"), "worker_delegations", ["status"], unique=False)
    op.create_index(op.f("ix_worker_delegations_task_run_id"), "worker_delegations", ["task_run_id"], unique=False)
    op.create_index("ix_worker_delegations_to_status", "worker_delegations", ["to_worker_id", "status"], unique=False)
    op.create_index(op.f("ix_worker_delegations_to_worker_id"), "worker_delegations", ["to_worker_id"], unique=False)
