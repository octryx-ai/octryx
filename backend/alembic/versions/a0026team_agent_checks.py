"""Team agent checks: the same versioned rules, owned by a team and run in every Workspace linked to it."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0026team_agent_checks"
down_revision: str | None = "a0025agent_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "team_agent_checks",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id"), nullable=False),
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
        sa.UniqueConstraint("team_id", "key", "version", name="uq_team_agent_checks_version"),
    )
    op.create_index("ix_team_agent_checks_team_id", "team_agent_checks", ["team_id"])
    op.create_index("ix_team_agent_checks_key", "team_agent_checks", ["key"])
    op.create_index("ix_team_agent_checks_state", "team_agent_checks", ["state"])
    op.create_index("ix_team_agent_checks_created_at", "team_agent_checks", ["created_at"])


def downgrade() -> None:
    op.drop_table("team_agent_checks")
