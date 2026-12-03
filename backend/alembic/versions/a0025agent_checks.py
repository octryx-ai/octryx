"""Agent checks defined in the platform: versioned rules in words the review bot runs on pull requests."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0025agent_checks"
down_revision: str | None = "a0024team_facts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_checks",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("rule", sa.Text(), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("author", sa.JSON(), nullable=False),
        sa.Column("edits", sa.JSON(), nullable=False),
        sa.Column("decision", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("workspace_id", "key", "version", name="uq_agent_checks_version"),
    )
    op.create_index("ix_agent_checks_workspace_id", "agent_checks", ["workspace_id"])
    op.create_index("ix_agent_checks_key", "agent_checks", ["key"])
    op.create_index("ix_agent_checks_state", "agent_checks", ["state"])
    op.create_index("ix_agent_checks_created_at", "agent_checks", ["created_at"])


def downgrade() -> None:
    op.drop_table("agent_checks")
