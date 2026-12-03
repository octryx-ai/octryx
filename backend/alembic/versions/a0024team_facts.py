"""Dated team facts (work per person and customer, delivery outcomes), kept 180 days unless a retention policy says
otherwise."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision: str = "a0024team_facts"
down_revision: str | None = "a0023clearance_withdrawn"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_TTL_DAYS = 180
ENTITIES = ("team_facts", "outcome_facts")


def _counts(*names: str) -> list[sa.Column]:
    return [sa.Column(name, sa.Integer(), nullable=False, server_default="0") for name in names]


def upgrade() -> None:
    op.create_table(
        "team_facts_daily",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("subject_kind", sa.String(20), nullable=False),
        sa.Column("subject_key", sa.String(200), nullable=False),
        sa.Column("item_kind", sa.String(60), nullable=False, server_default=""),
        *_counts("opened", "closed", "blocked"),
        sa.Column("cycle_seconds_sum", sa.BigInteger(), nullable=False, server_default="0"),
        *_counts("cycle_count"),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("project_id", "day", "subject_kind", "subject_key", "item_kind",
                            name="uq_team_facts_daily_key"),
    )
    op.create_index("ix_team_facts_daily_project_id", "team_facts_daily", ["project_id"])
    op.create_index("ix_team_facts_daily_day", "team_facts_daily", ["day"])
    op.create_table(
        "outcome_facts_daily",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("epic_key", sa.String(120), nullable=False, server_default=""),
        sa.Column("repository", sa.String(300), nullable=False, server_default=""),
        *_counts("merged", "first_pass_merged", "merged_after_rounds_1", "merged_after_rounds_2",
                 "merged_after_rounds_3", "merged_after_rounds_4plus", "review_rounds_sum"),
        sa.Column("lead_seconds_sum", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("cost_api_usd_sum", sa.Numeric(14, 4), nullable=False, server_default="0"),
        sa.Column("cost_seat_equivalent_usd_sum", sa.Numeric(14, 4), nullable=False, server_default="0"),
        *_counts("reverted", "checks_first_reports", "checks_first_green"),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("project_id", "day", "epic_key", "repository", name="uq_outcome_facts_daily_key"),
    )
    op.create_index("ix_outcome_facts_daily_project_id", "outcome_facts_daily", ["project_id"])
    op.create_index("ix_outcome_facts_daily_day", "outcome_facts_daily", ["day"])
    op.create_table(
        "team_facts_salts",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), primary_key=True),
        sa.Column("salt", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    policies = sa.table("retention_policies", sa.column("id", sa.String), sa.column("entity_type", sa.String),
                        sa.column("ttl_days", sa.Integer), sa.column("action", sa.String),
                        sa.column("is_active", sa.Boolean), sa.column("created_at", sa.DateTime),
                        sa.column("updated_at", sa.DateTime))
    connection = op.get_bind()
    now = datetime.now(UTC).replace(tzinfo=None)
    for entity in ENTITIES:
        exists = connection.execute(sa.select(policies.c.id).where(policies.c.entity_type == entity)).first()
        if exists is None:
            connection.execute(policies.insert().values(id=str(uuid.uuid4()), entity_type=entity,
                                                        ttl_days=DEFAULT_TTL_DAYS, action="delete", is_active=True,
                                                        created_at=now, updated_at=now))


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("DELETE FROM retention_policies WHERE entity_type IN ('team_facts', 'outcome_facts')"))
    op.drop_table("team_facts_salts")
    op.drop_index("ix_outcome_facts_daily_day", table_name="outcome_facts_daily")
    op.drop_index("ix_outcome_facts_daily_project_id", table_name="outcome_facts_daily")
    op.drop_table("outcome_facts_daily")
    op.drop_index("ix_team_facts_daily_day", table_name="team_facts_daily")
    op.drop_index("ix_team_facts_daily_project_id", table_name="team_facts_daily")
    op.drop_table("team_facts_daily")
